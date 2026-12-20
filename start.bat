
@echo off
setlocal EnableExtensions
cd /d "%~dp0"

title CLIPTORA - Development Server

set "CLIPTORA_LAUNCHER=%~f0"

powershell.exe -NoLogo -NoProfile -ExecutionPolicy Bypass -Command ^
 "$source = [System.IO.File]::ReadAllText($env:CLIPTORA_LAUNCHER); $marker = 'REM ==== CLIPTORA POWERSHELL ===='; $offset = $source.LastIndexOf($marker); if ($offset -lt 0) { throw 'Invalid launcher' }; & ([ScriptBlock]::Create($source.Substring($offset + $marker.Length)))"

set "RESULT=%ERRORLEVEL%"

if not "%RESULT%"=="0" (
    echo.
    echo CLIPTORA launcher stopped with an error.
    pause
)

exit /b %RESULT%


REM ==== CLIPTORA POWERSHELL ====

$ErrorActionPreference = 'Stop'

# ==================================================
# CONFIGURATION
# ==================================================

$script:root = Split-Path -Parent $env:CLIPTORA_LAUNCHER

$script:appDir = Join-Path $script:root 'app'
$script:bootstrapDir = Join-Path $script:root 'bootstrap'
$script:configDir = Join-Path $script:root 'config'
$script:routesDir = Join-Path $script:root 'routes'
$script:workersDir = Join-Path $script:appDir 'workers'

# One standard Python environment for all CLIPTORA services.
$script:venvDir = Join-Path $script:root '.venv'
$script:venvScripts = Join-Path $script:venvDir 'Scripts'
$script:python = Join-Path $script:venvScripts 'python.exe'

$script:vite = Join-Path `
    $script:root 'node_modules\vite\bin\vite.js'

$script:viteOverlay = Join-Path `
    $script:root '.cliptora-launcher.vite.config.mjs'

$script:backendHost = '127.0.0.1'
$script:frontendHost = '127.0.0.1'

$script:preferredBackendPort = 8100
$script:preferredFrontendPort = 5173

$script:backendPort = 0
$script:frontendPort = 0

$script:backendUrl = ''
$script:frontendUrl = ''

$script:node = $null

$script:backendProcess = $null
$script:frontendProcess = $null
$script:schedulerProcess = $null
$script:telegramProcess = $null
$script:telegramConfigured = $false

$script:nextBackendAttempt = [datetime]::MinValue
$script:nextFrontendAttempt = [datetime]::MinValue
$script:nextSchedulerAttempt = [datetime]::MinValue
$script:nextTelegramAttempt = [datetime]::MinValue

$script:exitCode = 0

# ==================================================
# LOGGING
# ==================================================

function Step {
    param([string]$Message)

    Write-Host ''
    Write-Host ">> $Message" -ForegroundColor Cyan
}

function Success {
    param([string]$Message)

    Write-Host "[OK] $Message" -ForegroundColor Green
}

function Warning {
    param([string]$Message)

    Write-Host "[WARNING] $Message" -ForegroundColor Yellow
}

function Require-File {
    param([string]$Path)

    if (-not (Test-Path -LiteralPath $Path -PathType Leaf)) {
        throw "Missing file: $Path"
    }
}

# ==================================================
# UNIFIED PYTHON ENVIRONMENT
# ==================================================

function Configure-Python {

    Step 'Configuring standard Python environment...'

    Require-File $script:python

    $env:VIRTUAL_ENV = $script:venvDir

    Remove-Item Env:PYTHONHOME -ErrorAction SilentlyContinue
    Remove-Item Env:PYTHONPATH -ErrorAction SilentlyContinue

    $env:PYTHONNOUSERSITE = '1'
    $env:PYTHONUTF8 = '1'
    $env:PYTHONIOENCODING = 'utf-8'
    $env:PYTHONUNBUFFERED = '1'

    $env:HF_HUB_DISABLE_XET = '1'

    $env:PATH = "$script:venvScripts;$env:PATH"

    # Check the real environment and core dependencies.
    $check = @'
import sys
from pathlib import Path

expected = Path(sys.argv[1]).resolve()
actual = Path(sys.prefix).resolve()

print("Python:", sys.executable)
print("Environment:", actual)

if actual != expected:
    raise SystemExit(
        "CLIPTORA must use its standard .venv environment"
    )

import fastapi
import uvicorn
import av
import faster_whisper

print("FastAPI:", fastapi.__version__)
print("Uvicorn:", uvicorn.__version__)
print("PyAV:", av.__version__)
print("Faster Whisper:", faster_whisper.__version__)
print("PyAV path:", av.__file__)

# Ensure the PyAV version accepts metadata_errors.
import io

try:
    av.open(
        io.BytesIO(b""),
        mode="r",
        metadata_errors="ignore"
    )
except TypeError as exc:
    raise SystemExit(
        "Incompatible PyAV: " + str(exc)
    )
except av.error.InvalidDataError:
    pass

print("PyAV metadata_errors: compatible")
print("Python environment: OK")
'@

    $check | & $script:python - $script:venvDir

    if ($LASTEXITCODE -ne 0) {
        throw 'Python environment validation failed.'
    }

    Success "Unified Python: $script:python"
}

# ==================================================
# LOCAL AI RUNTIME
# ==================================================

function Check-AIRuntime {

    Step 'Checking local AI runtime...'

    $check = @'
from importlib.util import find_spec

modules = [
    "llama_cpp",
    "torch",
    "ctranslate2",
    "edge_tts",
]

for module in modules:
    status = "OK" if find_spec(module) else "MISSING"
    print(f"{module}: {status}")
'@

    try {
        $check | & $script:python -

        if ($LASTEXITCODE -ne 0) {
            Warning 'Optional AI runtime check failed.'
        }
    }
    catch {
        Warning 'Optional AI runtime check failed.'
    }
}

# ==================================================
# FFMPEG
# ==================================================

function Configure-FFmpeg {

    Step 'Checking FFmpeg...'

    $ffmpegBin = 'C:\ffmpeg\bin'

    if (Test-Path -LiteralPath $ffmpegBin) {
        $env:PATH = "$ffmpegBin;$env:PATH"
    }

    if (Get-Command ffmpeg.exe -ErrorAction SilentlyContinue) {
        Success 'FFmpeg available'
    }
    else {
        Warning 'FFmpeg not found'
    }
}

# ==================================================
# DYNAMIC PORTS
# ==================================================

function Test-PortAvailable {
    param(
        [string]$HostAddress,
        [int]$Port
    )

    $listener = $null

    try {
        $address = [System.Net.IPAddress]::Parse(
            $HostAddress
        )

        $listener = [System.Net.Sockets.TcpListener]::new(
            $address,
            $Port
        )

        $listener.Start()

        return $true
    }
    catch {
        return $false
    }
    finally {
        if ($null -ne $listener) {
            try {
                $listener.Stop()
            }
            catch {}
        }
    }
}

function Find-FreePort {
    param(
        [int]$StartPort,
        [string]$HostAddress = '127.0.0.1',
        [int[]]$Exclude = @()
    )

    for ($port = $StartPort; $port -le 65535; $port++) {

        if ($port -in $Exclude) {
            continue
        }

        if (Test-PortAvailable `
            -HostAddress $HostAddress `
            -Port $port) {

            return $port
        }
    }

    throw 'No available TCP port found.'
}

function Configure-Ports {

    Step 'Detecting available ports...'

    $script:backendPort = Find-FreePort `
        -StartPort $script:preferredBackendPort `
        -HostAddress $script:backendHost

    $script:frontendPort = Find-FreePort `
        -StartPort $script:preferredFrontendPort `
        -HostAddress $script:frontendHost `
        -Exclude @($script:backendPort)

    $script:backendUrl = (
        "http://127.0.0.1:{0}" -f $script:backendPort
    )

    $script:frontendUrl = (
        "http://localhost:{0}" -f $script:frontendPort
    )

    Success "Backend Port: $script:backendPort"
    Success "Frontend Port: $script:frontendPort"
}

# ==================================================
# ENVIRONMENT VARIABLES
# ==================================================

function Configure-Environment {

    Step 'Configuring CLIPTORA environment...'

    $env:CLIPTORA_API_URL = $script:backendUrl

    $env:CLIPTORA_BACKEND_PORT = (
        [string]$script:backendPort
    )

    $env:CLIPTORA_FRONTEND_PORT = (
        [string]$script:frontendPort
    )

    $env:VITE_PROXY_TARGET = $script:backendUrl
    $env:API_PROXY_TARGET = $script:backendUrl

    # Requests use Vite's relative /api proxy.
    $env:VITE_API_BASE_URL = ''
    $env:VITE_BACKEND_URL = $script:backendUrl
    $env:APP_BACKEND_URL = $script:backendUrl

    $env:FRONTEND_ORIGIN = $script:frontendUrl
    $env:APP_URL = $script:frontendUrl

    $existingToken = [Environment]::GetEnvironmentVariable(
        'TELEGRAM_BOT_TOKEN'
    )
    if ([string]::IsNullOrWhiteSpace($existingToken)) {
        $existingToken = [Environment]::GetEnvironmentVariable(
            'CLIPTORA_TELEGRAM_BOT_TOKEN'
        )
    }

    if (-not [string]::IsNullOrWhiteSpace($existingToken)) {
        $script:telegramConfigured = $true
    }

    $envFile = Join-Path $script:root '.env'

    if (
        -not $script:telegramConfigured -and
        (Test-Path -LiteralPath $envFile -PathType Leaf)
    ) {
        $tokenLine = Get-Content -LiteralPath $envFile |
            Where-Object {
                $_ -match '^\s*(TELEGRAM_BOT_TOKEN|CLIPTORA_TELEGRAM_BOT_TOKEN)\s*='
            } |
            Select-Object -Last 1

        if ($tokenLine) {
            $token = ($tokenLine -split '=', 2)[1].Trim()

            if (
                $token.Length -ge 2 -and
                (($token[0] -eq '"' -and $token[-1] -eq '"') -or
                 ($token[0] -eq "'" -and $token[-1] -eq "'"))
            ) {
                $token = $token.Substring(1, $token.Length - 2)
            }

            if (-not [string]::IsNullOrWhiteSpace($token)) {
                $env:TELEGRAM_BOT_TOKEN = $token
                $env:CLIPTORA_TELEGRAM_BOT_TOKEN = $token
                $script:telegramConfigured = $true
            }
        }
    }

    Success 'Environment configured'

    if ($script:telegramConfigured) {
        Success 'Telegram worker enabled; legacy token fallback available'
    }
    else {
        Success 'Telegram worker enabled; resolving database credentials'
    }
}

# ==================================================
# VITE PROXY CONFIGURATION
# ==================================================

function Configure-ViteProxy {

    Step 'Configuring Vite API proxy...'

    $content = @'
import {
  defineConfig,
  loadConfigFromFile,
} from 'vite';

import {
  existsSync,
} from 'node:fs';

import {
  resolve,
} from 'node:path';

export default defineConfig(async (env) => {
  const root = process.cwd();

  const candidates = [
    'vite.config.ts',
    'vite.config.mts',
    'vite.config.js',
    'vite.config.mjs',
    'vite.config.cts',
    'vite.config.cjs',
  ];

  const configFile = candidates
    .map((name) => resolve(root, name))
    .find((file) => existsSync(file));

  if (!configFile) {
    throw new Error(
      'Original Vite configuration not found.'
    );
  }

  const loaded = await loadConfigFromFile(
    env,
    configFile,
    root
  );

  if (!loaded) {
    throw new Error(
      'Unable to load original Vite config.'
    );
  }

  const apiTarget =
    process.env.CLIPTORA_API_URL;

  if (!apiTarget) {
    throw new Error(
      'CLIPTORA_API_URL is missing.'
    );
  }

  const frontendPort = Number(
    process.env.CLIPTORA_FRONTEND_PORT || 5173
  );

  const original = loaded.config;

  const server = {
    ...(original.server || {}),
  };

  const oldProxy = server.proxy || {};
  const otherProxies = {};

  for (const [key, value] of Object.entries(oldProxy)) {
    const normalized = key
      .replace(/^\^/, '')
      .replace(/\\\//g, '/');

    const interceptsManaged =
      normalized === '/api' ||
      normalized.startsWith('/api/') ||
      normalized.startsWith('/api(') ||
      normalized.startsWith('/api?') ||
      normalized.startsWith('/api*') ||
      normalized === '/storage' ||
      normalized === '/';

    if (!interceptsManaged) {
      otherProxies[key] = value;
    }
  }

  server.proxy = {
    '/api': {
      target: apiTarget,
      changeOrigin: true,
      secure: false,
      ws: true,
    },
    '/storage': {
      target: apiTarget,
      changeOrigin: true,
      secure: false,
    },
    ...otherProxies,
    '/': {
      target: apiTarget,
      changeOrigin: true,
      secure: false,
      bypass(req) {
        if (req.headers['x-inertia'] !== 'true') {
          return req.url;
        }
      },
    },
  };

  server.host = '127.0.0.1';
  server.port = frontendPort;
  server.strictPort = true;

  const finalConfig = {
    ...original,
    server,
  };

  console.log('');
  console.log('======================================');
  console.log(' CLIPTORA VITE API PROXY');
  console.log('======================================');
  console.log(' Target:', apiTarget);
  console.log(' Frontend port:', frontendPort);
  console.log('======================================');

  return finalConfig;
});
'@

    [System.IO.File]::WriteAllText(
        $script:viteOverlay,
        $content,
        [System.Text.UTF8Encoding]::new($false)
    )

    Success "API proxy: $script:backendUrl"
}

# ==================================================
# PROCESS MANAGEMENT
# ==================================================

function Test-Running {
    param(
        [System.Diagnostics.Process]$Process
    )

    if ($null -eq $Process) {
        return $false
    }

    try {
        $Process.Refresh()
        return (-not $Process.HasExited)
    }
    catch {
        return $false
    }
}

function Stop-ProcessTree {
    param(
        [string]$Name,
        [System.Diagnostics.Process]$Process
    )

    if (-not (Test-Running $Process)) {
        return
    }

    try {
        Write-Host "Stopping $Name..." `
            -ForegroundColor Yellow

        $taskkill = Join-Path `
            $env:SystemRoot 'System32\taskkill.exe'

        & $taskkill /PID $Process.Id /T /F 2>&1 |
            Out-Null
    }
    catch {
        Warning "Could not stop $Name"
    }
}

# ==================================================
# SCHEDULER DISCOVERY
# ==================================================

function Find-ExistingSchedulers {

    return @(
        Get-CimInstance Win32_Process `
            -Filter "Name = 'python.exe' OR Name = 'pythonw.exe'" `
            -ErrorAction SilentlyContinue |
        Where-Object {
            $_.CommandLine -match `
                'app\.workers\.ScheduleRunner'
        }
    )
}

function Assert-NoExternalScheduler {

    $existing = @(Find-ExistingSchedulers)

    if ($existing.Count -gt 0) {

        $ids = (
            $existing |
            ForEach-Object { $_.ProcessId } |
            Sort-Object -Unique
        ) -join ', '

        throw (
            "Existing ScheduleRunner detected (PID: $ids). " +
            "Close the previous CLIPTORA instance first."
        )
    }
}

# ==================================================
# FASTAPI
# ==================================================

function Start-Backend {

    Step "Starting FastAPI on $script:backendUrl..."

    try {

        $arguments = (
            '-u -m uvicorn main:app ' +
            '--host {0} --port {1}' -f `
            $script:backendHost,
            $script:backendPort
        )

        $script:backendProcess = Start-Process `
            -FilePath $script:python `
            -ArgumentList $arguments `
            -WorkingDirectory $script:root `
            -NoNewWindow `
            -PassThru

        Success "FastAPI PID: $($script:backendProcess.Id)"
    }
    catch {
        $script:backendProcess = $null
        Warning "FastAPI error: $($_.Exception.Message)"
    }

    $script:nextBackendAttempt = (
        [datetime]::UtcNow.AddSeconds(5)
    )
}

# ==================================================
# REACT / VITE
# ==================================================

function Start-Frontend {

    Step "Starting React on $script:frontendUrl..."

    try {

        $arguments = (
            "`"$script:vite`" " +
            "--config `"$script:viteOverlay`" " +
            "--host $script:frontendHost " +
            "--port $script:frontendPort " +
            "--strictPort"
        )

        $script:frontendProcess = Start-Process `
            -FilePath $script:node `
            -ArgumentList $arguments `
            -WorkingDirectory $script:root `
            -NoNewWindow `
            -PassThru

        Success "React PID: $($script:frontendProcess.Id)"
    }
    catch {
        $script:frontendProcess = $null
        Warning "React error: $($_.Exception.Message)"
    }

    $script:nextFrontendAttempt = (
        [datetime]::UtcNow.AddSeconds(5)
    )
}

# ==================================================
# SCHEDULE RUNNER
# ==================================================

function Start-Scheduler {

    Step 'Starting Schedule Runner...'

    try {

        Assert-NoExternalScheduler

        $script:schedulerProcess = Start-Process `
            -FilePath $script:python `
            -ArgumentList '-u -m app.workers.ScheduleRunner' `
            -WorkingDirectory $script:root `
            -NoNewWindow `
            -PassThru

        Success "Scheduler PID: $($script:schedulerProcess.Id)"
    }
    catch {
        $script:schedulerProcess = $null
        Warning "Scheduler error: $($_.Exception.Message)"
    }

    $script:nextSchedulerAttempt = (
        [datetime]::UtcNow.AddSeconds(5)
    )
}

# ==================================================
# TELEGRAM WORKFLOW RUNNER
# ==================================================

function Start-Telegram {


    Step 'Starting Telegram Workflow Runner...'

    try {
        $script:telegramProcess = Start-Process `
            -FilePath $script:python `
            -ArgumentList '-u -m app.workers.TelegramWorkflowRunner' `
            -WorkingDirectory $script:root `
            -NoNewWindow `
            -PassThru

        Success "Telegram Runner PID: $($script:telegramProcess.Id)"
    }
    catch {
        $script:telegramProcess = $null
        Warning "Telegram Runner error: $($_.Exception.Message)"
    }

    $script:nextTelegramAttempt = (
        [datetime]::UtcNow.AddSeconds(10)
    )
}

# ==================================================
# SOURCE WATCHER
# ==================================================

function Get-SourceStamp {

    $watchRoots = @(
        $script:appDir,
        $script:bootstrapDir,
        $script:configDir,
        $script:routesDir
    ) | Where-Object { Test-Path -LiteralPath $_ }

    $files = @(
        foreach ($dir in $watchRoots) {
            Get-ChildItem `
                -LiteralPath $dir `
                -Recurse `
                -File `
                -Filter '*.py' `
                -ErrorAction SilentlyContinue
        }
        $mainFile = Join-Path $script:root 'main.py'
        if (Test-Path -LiteralPath $mainFile) {
            Get-Item -LiteralPath $mainFile
        }
    ) | Sort-Object FullName -Unique

    $items = foreach ($file in $files) {

        '{0}|{1}|{2}' -f `
            $file.FullName, `
            $file.LastWriteTimeUtc.Ticks, `
            $file.Length
    }

    return ($items -join "`n")
}

# ==================================================
# RESTART ALL PYTHON SERVICES
# ==================================================

function Restart-PythonServices {

    Step 'Restarting Python services...'

    Stop-ProcessTree `
        -Name 'Schedule Runner' `
        -Process $script:schedulerProcess

    Stop-ProcessTree `
        -Name 'FastAPI' `
        -Process $script:backendProcess

    Stop-ProcessTree `
        -Name 'Telegram Workflow Runner' `
        -Process $script:telegramProcess

    $script:schedulerProcess = $null
    $script:backendProcess = $null
    $script:telegramProcess = $null

    Start-Backend
    Start-Scheduler
    Start-Telegram

    Success 'Python services restarted'
}

# ==================================================
# MAIN
# ==================================================

try {

    Write-Host ''
    Write-Host '==================================================' `
        -ForegroundColor Magenta
    Write-Host '                    CLIPTORA                      ' `
        -ForegroundColor Magenta
    Write-Host '             DEVELOPMENT SERVER                   ' `
        -ForegroundColor Magenta
    Write-Host '==================================================' `
        -ForegroundColor Magenta
    Write-Host ''

    Write-Host 'Mode: Windows Native'
    Write-Host 'Python: Standard .venv' -ForegroundColor Green
    Write-Host 'Dynamic Ports: Enabled' -ForegroundColor Green
    Write-Host 'Forced API Proxy: Enabled' -ForegroundColor Green
    Write-Host 'Auto Restart: Enabled' -ForegroundColor Green

    Step 'Checking project...'

    Require-File (
        Join-Path $script:root 'main.py'
    )

    Require-File (
        Join-Path $script:bootstrapDir 'app.py'
    )

    Require-File (
        Join-Path $script:workersDir 'ScheduleRunner.py'
    )

    Require-File (
        Join-Path $script:workersDir 'TelegramWorkflowRunner.py'
    )

    Require-File (
        Join-Path $script:root 'package.json'
    )

    Require-File $script:vite

    Configure-Python

    $nodeCommand = Get-Command node.exe `
        -ErrorAction SilentlyContinue

    if (-not $nodeCommand) {
        throw 'Node.js not found.'
    }

    $script:node = $nodeCommand.Source

    Success "Python: $script:python"
    Success "Node.js: $script:node"

    Check-AIRuntime
    Configure-FFmpeg

    Configure-Ports
    Configure-Environment
    Configure-ViteProxy

    # Do not silently reuse a Scheduler from another environment.
    Assert-NoExternalScheduler

    Step 'Initializing source watcher...'

    $sourceStamp = Get-SourceStamp

    $sourcePending = $false
    $sourceLastChange = [datetime]::MinValue

    Success 'Python source watcher ready'

    Start-Backend
    Start-Frontend
    Start-Scheduler
    Start-Telegram

    Write-Host ''
    Write-Host '==================================================' `
        -ForegroundColor Green
    Write-Host '                 CLIPTORA LAUNCHED                 ' `
        -ForegroundColor Green
    Write-Host '==================================================' `
        -ForegroundColor Green
    Write-Host ''

    Write-Host "FastAPI: $script:backendUrl/docs" `
        -ForegroundColor Cyan

    Write-Host "React:   $script:frontendUrl" `
        -ForegroundColor Cyan

    Write-Host "Proxy:   /api -> $script:backendUrl" `
        -ForegroundColor Cyan

    Write-Host "Python:  $script:python" `
        -ForegroundColor Cyan

    Write-Host ''
    Write-Host 'Press Ctrl+C to stop CLIPTORA.' `
        -ForegroundColor Yellow

    # ==================================================
    # MONITOR LOOP
    # ==================================================

    while ($true) {

        Start-Sleep -Milliseconds 800

        $currentTime = [datetime]::UtcNow

        # ----------------------------------------------
        # Python source changes
        # ----------------------------------------------

        $newStamp = Get-SourceStamp

        if ($newStamp -ne $sourceStamp) {

            $sourceStamp = $newStamp
            $sourcePending = $true
            $sourceLastChange = $currentTime

            Write-Host ''
            Write-Host '[SOURCE CHANGE] Python files updated.' `
                -ForegroundColor Cyan
        }

        # ----------------------------------------------
        # Restart both backend and scheduler
        # ----------------------------------------------

        if ($sourcePending) {

            $elapsed = (
                $currentTime - $sourceLastChange
            ).TotalMilliseconds

            if ($elapsed -ge 900) {

                Restart-PythonServices

                $sourcePending = $false

                continue
            }
        }

        # ----------------------------------------------
        # Recover FastAPI
        # ----------------------------------------------

        if (
            -not $sourcePending -and
            -not (Test-Running $script:backendProcess) -and
            $currentTime -ge $script:nextBackendAttempt
        ) {

            Warning 'FastAPI stopped. Attempting recovery.'

            Start-Backend
        }

        # ----------------------------------------------
        # Recover React
        # ----------------------------------------------

        if (
            -not (Test-Running $script:frontendProcess) -and
            $currentTime -ge $script:nextFrontendAttempt
        ) {

            Warning 'React stopped. Attempting recovery.'

            Start-Frontend
        }

        # ----------------------------------------------
        # Recover Schedule Runner
        # ----------------------------------------------

        if (
            -not $sourcePending -and
            -not (Test-Running $script:schedulerProcess) -and
            $currentTime -ge $script:nextSchedulerAttempt
        ) {

            Warning 'Schedule Runner stopped. Attempting recovery.'

            Start-Scheduler
        }

        # ----------------------------------------------
        # Recover Telegram Workflow Runner
        # ----------------------------------------------

        if (
            -not $sourcePending -and
            -not (Test-Running $script:telegramProcess) -and
            $currentTime -ge $script:nextTelegramAttempt
        ) {

            Warning 'Telegram Runner stopped. Attempting recovery.'

            Start-Telegram
        }
    }
}
catch {

    $script:exitCode = 1

    Write-Host ''
    Write-Host '==================================================' `
        -ForegroundColor Red
    Write-Host '                   LAUNCHER ERROR                 ' `
        -ForegroundColor Red
    Write-Host '==================================================' `
        -ForegroundColor Red

    Write-Host $_.Exception.Message -ForegroundColor Red
}
finally {

    Write-Host ''
    Write-Host 'Stopping CLIPTORA processes...' `
        -ForegroundColor Yellow

    Stop-ProcessTree `
        -Name 'Schedule Runner' `
        -Process $script:schedulerProcess

    Stop-ProcessTree `
        -Name 'Telegram Workflow Runner' `
        -Process $script:telegramProcess

    Stop-ProcessTree `
        -Name 'React' `
        -Process $script:frontendProcess

    Stop-ProcessTree `
        -Name 'FastAPI' `
        -Process $script:backendProcess

    Write-Host ''
    Write-Host 'CLIPTORA shutdown completed.' `
        -ForegroundColor Green
}

if ($script:exitCode -ne 0) {
    exit $script:exitCode
}

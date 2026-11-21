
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
    echo CLIPTORA launcher stopped.
    pause
)

exit /b %RESULT%


REM ==== CLIPTORA POWERSHELL ====

$ErrorActionPreference = 'Stop'

# ==================================================
# CONFIGURATION
# ==================================================

$script:root = Split-Path -Parent $env:CLIPTORA_LAUNCHER

$script:backendDir = Join-Path $script:root 'backend'
$script:frontendDir = Join-Path $script:root 'frontend'
$script:appDir = Join-Path $script:backendDir 'app'
$script:workersDir = Join-Path $script:appDir 'workers'

$script:vite = Join-Path `
    $script:frontendDir 'node_modules\vite\bin\vite.js'

$script:viteOverlay = Join-Path `
    $script:frontendDir '.cliptora-launcher.vite.config.mjs'

$script:qwenPython = Join-Path `
    $script:root '.venv-qwen\Scripts\python.exe'

$script:backendHost = '127.0.0.1'
$script:frontendHost = '127.0.0.1'

$script:preferredBackendPort = 8100
$script:preferredFrontendPort = 5173

$script:backendPort = 0
$script:frontendPort = 0

$script:backendUrl = ''
$script:frontendUrl = ''

$script:python = $null
$script:node = $null

$script:backendProcess = $null
$script:frontendProcess = $null
$script:schedulerProcess = $null

$script:schedulerExternal = $false

$script:nextBackendAttempt = [datetime]::MinValue
$script:nextFrontendAttempt = [datetime]::MinValue
$script:nextSchedulerAttempt = [datetime]::MinValue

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
# PORT DETECTION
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

    throw "No free TCP port found."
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
    Success "Backend URL: $script:backendUrl"
    Success "Frontend URL: $script:frontendUrl"
}

# ==================================================
# ENVIRONMENT
# ==================================================

function Configure-Environment {

    Step 'Configuring environment...'

    $env:CLIPTORA_API_URL = $script:backendUrl

    $env:CLIPTORA_BACKEND_PORT = (
        [string]$script:backendPort
    )

    $env:CLIPTORA_FRONTEND_PORT = (
        [string]$script:frontendPort
    )

    $env:VITE_PROXY_TARGET = $script:backendUrl
    $env:API_PROXY_TARGET = $script:backendUrl

    # Use relative /api requests through Vite.
    $env:VITE_API_BASE_URL = ''
    $env:VITE_BACKEND_URL = $script:backendUrl

    $env:FRONTEND_ORIGIN = $script:frontendUrl

    $env:HF_HUB_DISABLE_XET = '1'

    Success 'Environment configured'
}

# ==================================================
# PYTHON
# ==================================================

function Test-Python {
    param([string]$Candidate)

    if (-not (Test-Path -LiteralPath $Candidate -PathType Leaf)) {
        return $false
    }

    try {
        & $Candidate -c 'import fastapi, uvicorn' `
            2>$null | Out-Null

        return ($LASTEXITCODE -eq 0)
    }
    catch {
        return $false
    }
}

function Find-Python {

    $candidates = @(
        $script:qwenPython,
        (Join-Path $script:backendDir '.venv\Scripts\python.exe'),
        (Join-Path $script:root '.venv\Scripts\python.exe'),
        (Join-Path $script:backendDir 'venv\Scripts\python.exe'),
        (Join-Path $script:root 'venv\Scripts\python.exe')
    )

    $systemPython = Get-Command python.exe `
        -ErrorAction SilentlyContinue

    if ($systemPython) {
        $candidates += $systemPython.Source
    }

    foreach ($candidate in $candidates) {

        if (Test-Python $candidate) {
            return $candidate
        }
    }

    return $null
}

function Check-AIRuntime {

    Step 'Checking local AI runtime...'

    try {
        & $script:python -c 'from llama_cpp import Llama' `
            2>$null | Out-Null

        if ($LASTEXITCODE -eq 0) {
            Success 'llama-cpp-python available'
        }
        else {
            Warning 'llama-cpp-python unavailable'
        }
    }
    catch {
        Warning 'AI runtime check failed'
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
# VITE PROXY OVERRIDE
#
# Important:
# Load original Vite config.
# Replace the API proxy instead of merging it.
# Preserve plugins, aliases and other config.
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

  // Preserve non-API proxies.
  // Remove old rules that intercept /api.
  for (const [key, value] of Object.entries(oldProxy)) {

    const normalized = key
      .replace(/^\^/, '')
      .replace(/\\\//g, '/');

    const interceptsApi =
      normalized === '/api' ||
      normalized.startsWith('/api/') ||
      normalized.startsWith('/api(') ||
      normalized.startsWith('/api?') ||
      normalized.startsWith('/api*');

    if (!interceptsApi) {
      otherProxies[key] = value;
    }
  }

  // This is a complete replacement of API proxy rules.
  // It is NOT a merge with the previous /api target.
  server.proxy = {
    '/api': {
      target: apiTarget,
      changeOrigin: true,
      secure: false,
      ws: true,
    },
    ...otherProxies,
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
  console.log(
    ' Active API proxy:',
    finalConfig.server.proxy['/api'].target
  );
  console.log('======================================');
  console.log('');

  return finalConfig;
});
'@

    [System.IO.File]::WriteAllText(
        $script:viteOverlay,
        $content,
        [System.Text.UTF8Encoding]::new($false)
    )

    Success "API proxy forced to: $script:backendUrl"
    Success 'Original vite.config preserved'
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
        Write-Host "Stopping $Name..." -ForegroundColor Yellow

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
# SOURCE WATCHER
# ==================================================

function Get-SourceStamp {
    param([string]$Directory)

    if (-not (Test-Path -LiteralPath $Directory)) {
        return ''
    }

    $files = @(
        Get-ChildItem `
            -LiteralPath $Directory `
            -Recurse `
            -File `
            -Filter '*.py' `
            -ErrorAction SilentlyContinue |
        Sort-Object FullName
    )

    $items = foreach ($file in $files) {

        '{0}|{1}|{2}' -f `
            $file.FullName, `
            $file.LastWriteTimeUtc.Ticks, `
            $file.Length
    }

    return ($items -join "`n")
}

# ==================================================
# START FASTAPI
# ==================================================

function Start-Backend {

    Step "Starting FastAPI on $script:backendUrl..."

    try {

        $arguments = (
            '-u -m uvicorn app.main:app ' +
            '--host {0} --port {1}' -f `
            $script:backendHost,
            $script:backendPort
        )

        $script:backendProcess = Start-Process `
            -FilePath $script:python `
            -ArgumentList $arguments `
            -WorkingDirectory $script:backendDir `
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
# START REACT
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
            -WorkingDirectory $script:frontendDir `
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
# SCHEDULER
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

function Start-Scheduler {

    if ($script:schedulerExternal) {
        return
    }

    $existing = @(Find-ExistingSchedulers)

    if ($existing.Count -gt 0) {

        $script:schedulerExternal = $true

        Warning 'An existing Scheduler was found.'
        Warning 'Skipping duplicate Schedule Runner.'

        return
    }

    Step 'Starting Schedule Runner...'

    try {

        $script:schedulerProcess = Start-Process `
            -FilePath $script:python `
            -ArgumentList '-u -m app.workers.ScheduleRunner' `
            -WorkingDirectory $script:backendDir `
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
    Write-Host 'Dynamic Ports: Enabled' -ForegroundColor Green
    Write-Host 'Forced API Proxy: Enabled' -ForegroundColor Green
    Write-Host 'Auto Restart: Enabled' -ForegroundColor Green

    Step 'Checking project...'

    Require-File (
        Join-Path $script:appDir 'main.py'
    )

    Require-File (
        Join-Path $script:workersDir 'ScheduleRunner.py'
    )

    Require-File (
        Join-Path $script:frontendDir 'package.json'
    )

    Require-File $script:vite

    $script:python = Find-Python

    if (-not $script:python) {
        throw 'Python with FastAPI and Uvicorn not found.'
    }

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

    Step 'Initializing source watcher...'

    $apiStamp = Get-SourceStamp $script:appDir
    $workersStamp = Get-SourceStamp $script:workersDir

    $apiPending = $false
    $workersPending = $false

    $apiLastChange = [datetime]::MinValue
    $workersLastChange = [datetime]::MinValue

    Success 'Python source watcher ready'

    Start-Backend
    Start-Frontend
    Start-Scheduler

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

    Write-Host ''
    Write-Host 'Press Ctrl+C to stop CLIPTORA.' `
        -ForegroundColor Yellow

    # ==============================================
    # MONITOR LOOP
    # ==============================================

    while ($true) {

        Start-Sleep -Milliseconds 800

        $currentTime = [datetime]::UtcNow

        # ------------------------------------------
        # Detect backend changes
        # ------------------------------------------

        $newApiStamp = Get-SourceStamp $script:appDir

        if ($newApiStamp -ne $apiStamp) {

            $apiStamp = $newApiStamp
            $apiPending = $true
            $apiLastChange = $currentTime

            Write-Host ''
            Write-Host '[SOURCE CHANGE] Python files updated.' `
                -ForegroundColor Cyan
        }

        # ------------------------------------------
        # Detect scheduler changes
        # ------------------------------------------

        $newWorkersStamp = Get-SourceStamp $script:workersDir

        if ($newWorkersStamp -ne $workersStamp) {

            $workersStamp = $newWorkersStamp
            $workersPending = $true
            $workersLastChange = $currentTime
        }

        # ------------------------------------------
        # Restart FastAPI
        # ------------------------------------------

        if ($apiPending) {

            $elapsed = (
                $currentTime - $apiLastChange
            ).TotalMilliseconds

            if ($elapsed -ge 900) {

                Write-Host ''
                Write-Host '[HOT RELOAD] Restarting FastAPI...' `
                    -ForegroundColor Magenta

                Stop-ProcessTree `
                    -Name 'FastAPI' `
                    -Process $script:backendProcess

                $script:backendProcess = $null

                Start-Backend

                $apiPending = $false

                Success 'FastAPI restart requested'
            }
        }

        # ------------------------------------------
        # Restart Scheduler
        # ------------------------------------------

        if ($workersPending) {

            $elapsed = (
                $currentTime - $workersLastChange
            ).TotalMilliseconds

            if ($elapsed -ge 900) {

                Write-Host ''
                Write-Host '[SCHEDULER RELOAD] Restarting...' `
                    -ForegroundColor Magenta

                Stop-ProcessTree `
                    -Name 'Schedule Runner' `
                    -Process $script:schedulerProcess

                $script:schedulerProcess = $null

                Start-Scheduler

                $workersPending = $false
            }
        }

        # ------------------------------------------
        # Recover FastAPI
        # ------------------------------------------

        if (
            -not $apiPending -and
            -not (Test-Running $script:backendProcess) -and
            $currentTime -ge $script:nextBackendAttempt
        ) {

            Warning 'FastAPI stopped. Attempting recovery.'

            Start-Backend
        }

        # ------------------------------------------
        # Recover React
        # ------------------------------------------

        if (
            -not (Test-Running $script:frontendProcess) -and
            $currentTime -ge $script:nextFrontendAttempt
        ) {

            Warning 'React stopped. Attempting recovery.'

            Start-Frontend
        }

        # ------------------------------------------
        # Recover Scheduler
        # ------------------------------------------

        if (
            -not $script:schedulerExternal -and
            -not $workersPending -and
            -not (Test-Running $script:schedulerProcess) -and
            $currentTime -ge $script:nextSchedulerAttempt
        ) {

            Warning 'Scheduler stopped. Attempting recovery.'

            Start-Scheduler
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

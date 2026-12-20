import {
  useCallback,
  useEffect,
  useState,
} from 'react'

import {
  ArrowLeft,
  CheckCircle2,
  ExternalLink,
  Globe2,
  KeyRound,
  LoaderCircle,
  Monitor,
  Pause,
  Play,
  Plus,
  Puzzle,
  RefreshCw,
  Server,
  Trash2,
  UserCheck,
  Wifi,
  WifiOff,
  Bot,
  X,
} from 'lucide-react'

import { Link } from 'react-router-dom'
import { Header } from '../../components/common/Header'
import { useAppConfig } from '../../lib/appConfig'
import { BrowserLiveConsole } from '../../components/browser/BrowserLiveConsole'
import { api } from '../../lib/api'

type Credential = {
  id: number
  name: string
  provider: string
  auth_type: string
  created_at: string | null
  updated_at: string | null
}

type BrowserSession = {
  capture_id: string
  provider: string
  name: string
  browser_open: boolean
}

type SaveResult = {
  credential: Credential
  status: string
  warnings: string[]
}

type BridgeConnection = {
  id: string
  name: string
  status: string
  installation_id: string
  extension_version: string | null
  browser_name: string | null
  last_heartbeat_at: string | null
}

type BridgeAccount = {
  id: number
  connection_id: string
  credential_id: number | null
  provider: string
  account_id: string
  channel_id: string | null
  account_name: string
  username: string | null
  avatar_url: string | null
  channel_name: string | null
  connection_status: string
  session_status: string
  active: boolean
  last_verified_at: string | null
}

type BridgeJob = {
  job_id: string
  provider: string
  operation: string
  state: string
  progress: number
  error: string | null
  logs: Array<{ at: string; level: string; message: string }>
}

type PairingResult = {
  pairing_code: string
  expires_in: number
}

const providers = [
  { id: 'tiktok', name: 'TikTok' },
  { id: 'instagram', name: 'Instagram' },
  { id: 'youtube', name: 'YouTube' },
]

const panel =
  'rounded-2xl border border-[#e7e7eb] dark:border-[#374151] bg-white dark:bg-cl-dark-panel p-5 shadow-sm'

const button =
  'inline-flex min-h-9 items-center justify-center gap-2 rounded-lg border border-[#dedee3] dark:border-[#374151] bg-white dark:bg-cl-dark-panel px-3 py-2 text-xs font-semibold text-[#34343a] dark:text-[#f3f4f6] hover:bg-[#f7f7fa] dark:hover:bg-[#1f2937] disabled:cursor-not-allowed disabled:opacity-50'

const darkButton =
  `${button} border-[#d1d5db] dark:border-[#232329] bg-[#f8fafc] dark:bg-[#232329] text-gray-900 dark:text-white hover:bg-[#f8fafc] dark:hover:bg-[#3b3b42]`

export function SettingsPage() {
  const app = useAppConfig()
  const [healthy, setHealthy] =
    useState<boolean | null>(null)

  const [credentials, setCredentials] =
    useState<Credential[]>([])

  const [provider, setProvider] =
    useState('tiktok')

  const [name, setName] =
    useState('TikTok Personal')

  const [capture, setCapture] =
    useState<BrowserSession | null>(null)

  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [message, setMessage] = useState('')
  const [warnings, setWarnings] =
    useState<string[]>([])

  const [bridgeConnections, setBridgeConnections] =
    useState<BridgeConnection[]>([])

  const [bridgeAccounts, setBridgeAccounts] =
    useState<BridgeAccount[]>([])

  const [bridgeJobs, setBridgeJobs] =
    useState<BridgeJob[]>([])

  const [pairing, setPairing] =
    useState<PairingResult | null>(null)

  const [bridgeProvider, setBridgeProvider] =
    useState('youtube')

  const refresh = useCallback(async () => {
    const [rows, connections, accounts, jobs] = await Promise.all([
      api<Credential[]>('/credentials'),
      api<BridgeConnection[]>('/browser-bridge/connections'),
      api<BridgeAccount[]>('/browser-bridge/accounts'),
      api<BridgeJob[]>('/browser-bridge/jobs?limit=20'),
    ])
    setCredentials(rows)
    setBridgeConnections(connections)
    setBridgeAccounts(accounts)
    setBridgeJobs(jobs)
  }, [])

  useEffect(() => {
    let active = true
    const onBrowserAgent = () => { window.setTimeout(() => void refresh(), 500) }
    window.addEventListener('cliptora-browser-agent', onBrowserAgent)

    void api<{ status: string }>('/health')
      .then(() => {
        if (active) setHealthy(true)
      })
      .catch(() => {
        if (active) setHealthy(false)
      })

    void refresh().catch(reason => {
      if (active) {
        setError(
          reason instanceof Error
            ? reason.message
            : String(reason)
        )
      }
    })

    return () => {
      active = false
      window.removeEventListener('cliptora-browser-agent', onBrowserAgent)
    }
  }, [refresh])

  async function perform(
    action: () => Promise<void>
  ) {
    setBusy(true)
    setError('')
    setMessage('')
    setWarnings([])

    try {
      await action()
    } catch (reason) {
      setError(
        reason instanceof Error
          ? reason.message
          : String(reason)
      )
    } finally {
      setBusy(false)
    }
  }

  const start = () => void perform(async () => {
    const result = await api<BrowserSession>(
      '/credentials/browser/start',
      {
        method: 'POST',
        body: JSON.stringify({
          provider,
          name: name.trim(),
        }),
      },
    )

    setCapture(result)

    setMessage(
      'Chrome opened on the backend desktop. ' +
      'Log in manually, then click Save Session.',
    )
  })

  const reopen = (credential: Credential) =>
    void perform(async () => {
      const result = await api<BrowserSession>(
        `/credentials/${credential.id}/browser/open`,
        {
          method: 'POST',
        },
      )

      setCapture(result)

      setMessage(
        'Saved snapshot loaded into a temporary browser. ' +
        'Check your login status in Chrome.',
      )
    })

  const save = () => {
    if (!capture) return

    void perform(async () => {
      const result = await api<SaveResult>(
        `/credentials/browser/${capture.capture_id}/save`,
        {
          method: 'POST',
        },
      )

      setCapture(null)
      setWarnings(result.warnings)

      await refresh()

      setMessage(
        `${result.credential.name}: encrypted snapshot saved. ` +
        'Authentication is not automatically verified.',
      )
    })
  }

  const close = () => {
    if (!capture) return

    void perform(async () => {
      await api<void>(
        `/credentials/browser/${capture.capture_id}`,
        {
          method: 'DELETE',
        },
      )

      setCapture(null)

      setMessage(
        'Temporary browser closed and profile removed.',
      )
    })
  }

  const remove = (credential: Credential) => {
    if (
      !window.confirm(
        `Delete saved connection "${credential.name}"?`
      )
    ) {
      return
    }

    void perform(async () => {
      await api<void>(
        `/credentials/${credential.id}`,
        {
          method: 'DELETE',
        },
      )

      await refresh()

      setMessage('Connection deleted.')
    })
  }

  const browserCredentials = credentials.filter(
    row => row.auth_type === 'browser_session',
  )

  const apiCredentials = credentials.filter(
    row => !['browser_session', 'browser_bridge'].includes(row.auth_type),
  )

  const createPairing = () => void perform(async () => {
    const result = await api<PairingResult>(
      '/browser-bridge/pairing',
      {
        method: 'POST',
        body: JSON.stringify({
          name: `${app.name} Browser Bridge`,
        }),
      },
    )
    setPairing(result)
    setMessage(
      'Enter this one-time code in the extension. It expires in 10 minutes.',
    )
  })

  const discoverBridgeAccounts = () => void perform(async () => {
    const online = bridgeConnections.find(
      item => item.status === 'online',
    )
    if (!online) {
      throw new Error('Connect the Browser Bridge extension first.')
    }
    await api('/browser-bridge/accounts/discover', {
      method: 'POST',
      body: JSON.stringify({
        connection_id: online.id,
        provider: bridgeProvider,
      }),
    })
    setMessage(
      `Account discovery queued for ${bridgeProvider}. ` +
      'Keep the platform signed in inside Chrome.',
    )
    window.setTimeout(() => void refresh(), 1800)
  })

  const bridgeAccountAction = (
    account: BridgeAccount,
    action: 'verify' | 'refresh' | 'open',
  ) => void perform(async () => {
    await api(`/browser-bridge/accounts/${account.id}/action`, {
      method: 'POST',
      body: JSON.stringify({ action }),
    })
    setMessage(`${action} queued for ${account.account_name}.`)
    window.setTimeout(() => void refresh(), 1500)
  })

  const removeBridgeAccount = (
    account: BridgeAccount,
  ) => {
    if (!window.confirm(`Remove ${account.account_name} from ${app.name}?`)) {
      return
    }
    void perform(async () => {
      await api(`/browser-bridge/accounts/${account.id}`, {
        method: 'DELETE',
      })
      await refresh()
      setMessage('Browser Bridge account removed.')
    })
  }

  const renameBridgeCredential = (account: BridgeAccount) => {
    if (!account.credential_id) return
    const current = account.channel_name || account.account_name
    const name = window.prompt('Credential name', current)?.trim()
    if (!name || name === current) return
    void perform(async () => {
      await api(`/credentials/${account.credential_id}`, {
        method: 'PATCH',
        body: JSON.stringify({ name }),
      })
      await refresh()
      setMessage('Browser Bridge credential renamed.')
    })
  }

  const disconnectBridge = (connection: BridgeConnection) => {
    if (!window.confirm(`Disconnect ${connection.name} and remove its registered accounts?`)) return
    void perform(async () => {
      await api(`/browser-bridge/connections/${connection.id}`, {
        method: 'DELETE',
      })
      await refresh()
      setMessage('Browser Bridge disconnected.')
    })
  }

  return (
    <div className="min-h-screen bg-[#fafafa] dark:bg-[#1f2937] text-[#202024] dark:text-[#f3f4f6]">
      <Header />

      <main className="mx-auto max-w-4xl px-5 py-10">
        <Link
          to="/dashboard"
          className="inline-flex items-center gap-2 text-xs text-[#777] dark:text-[#b8bec7] hover:text-[#333] dark:hover:text-[#f3f4f6]"
        >
          <ArrowLeft size={15} />
          Back to projects
        </Link>

        <div className="mt-7">
          <p className="text-xs font-bold uppercase tracking-[.16em] text-violet-600 dark:text-violet-300">
            Workspace
          </p>

          <h1 className="mt-2 text-3xl font-bold">
            Settings & Connections
          </h1>

          <p className="mt-2 text-sm text-[#777] dark:text-[#b8bec7]">
            Manage your encrypted API credentials
            and browser session snapshots.
          </p>
        </div>

        {error && (
          <div
            role="alert"
            className="mt-5 rounded-lg border border-red-200 dark:border-red-900/70 bg-red-50 dark:bg-red-950/40 px-4 py-3 text-sm text-red-700 dark:text-red-300"
          >
            {error}
          </div>
        )}

        {message && (
          <div
            role="status"
            className="mt-5 rounded-lg border border-emerald-200 dark:border-emerald-900/70 bg-emerald-50 dark:bg-emerald-950/35 px-4 py-3 text-sm text-emerald-800 dark:text-emerald-300"
          >
            {message}
          </div>
        )}

        <section className={`${panel} mt-5`}>
          <div className="flex flex-wrap items-center justify-between gap-4">
            <div className="flex items-start gap-3">
              <span className="grid size-10 place-items-center rounded-xl bg-violet-50 text-violet-600 dark:bg-violet-950/50 dark:text-violet-300">
                <Bot size={19} />
              </span>
              <div>
                <h2 className="font-semibold">Telegram Bot Manager</h2>
                <p className="mt-1 max-w-xl text-xs leading-5 text-[#777] dark:text-[#b8bec7]">
                  Configure bot profiles, native commands, reusable messages, permissions, and synchronization without exposing tokens.
                </p>
              </div>
            </div>
            <Link to="/settings/telegram" className={darkButton}>
              Open manager
              <ExternalLink size={14} />
            </Link>
          </div>
        </section>

        {!!warnings.length && (
          <div
            role="status"
            className="mt-5 rounded-lg border border-amber-200 dark:border-amber-900/70 bg-amber-50 dark:bg-amber-950/35 px-4 py-3 text-xs text-amber-900 dark:text-amber-300"
          >
            Some IndexedDB records could not be captured:
            {' '}
            {warnings.join(' Â· ')}
          </div>
        )}

        <section className={`${panel} mt-6`}>
          <div className="flex flex-wrap items-start justify-between gap-3">
            <div className="flex items-center gap-3">
              <span className="grid size-10 place-items-center rounded-xl bg-violet-50 dark:bg-violet-950/40 text-violet-600 dark:text-violet-300">
                <Puzzle size={20} />
              </span>
              <div>
                <h2 className="font-semibold">
                  {app.name} Browser Agent
                </h2>
                <p className="mt-1 text-xs text-[#777] dark:text-[#b8bec7]">
                  Automatically authorized execution in your existing Chrome profile.
                </p>
              </div>
            </div>
            <button
              type="button"
              className={darkButton}
              disabled={busy}
              onClick={createPairing}
            >
              <Plus size={14} />
              Manual pairing fallback
            </button>
          </div>

          {pairing && (
            <div className="mt-4 rounded-xl border border-violet-200 dark:border-violet-900/70 bg-violet-50/70 dark:bg-violet-950/35 p-4">
              <p className="text-xs text-[#666] dark:text-[#b8bec7]">
                One-time pairing code
              </p>
              <strong className="mt-1 block font-mono text-2xl tracking-[.18em] text-violet-700 dark:text-violet-300">
                {pairing.pairing_code}
              </strong>
              <p className="mt-2 text-[11px] text-[#777] dark:text-[#b8bec7]">
                Open the unpacked {app.name} Browser Bridge extension and enter this code.
              </p>
            </div>
          )}

          <div className="mt-5 grid gap-3 sm:grid-cols-2">
            {bridgeConnections.map(connection => (
              <div
                key={connection.id}
                className="rounded-xl border border-[#e8e8ed] dark:border-[#374151] p-4"
              >
                <div className="flex items-center justify-between gap-3">
                  <strong className="text-sm">{connection.name}</strong>
                  <span className={`inline-flex items-center gap-1 rounded-full px-2 py-1 text-[10px] font-bold ${connection.status === 'online' ? 'bg-emerald-50 text-emerald-700 dark:bg-emerald-950/40 dark:text-emerald-300' : 'bg-gray-100 text-gray-600 dark:bg-gray-800 dark:text-gray-300'}`}>
                    {connection.status === 'online'
                      ? <Wifi size={11} />
                      : <WifiOff size={11} />}
                    {connection.status}
                  </span>
                </div>
                <p className="mt-2 text-[11px] text-[#777] dark:text-[#b8bec7]">
                  {connection.browser_name ?? 'browser'}
                  {' Â· '}
                  Extension {connection.extension_version ?? 'unknown'}
                </p>
                <p className="mt-1 text-[11px] text-[#777] dark:text-[#b8bec7]">
                  Last heartbeat: {connection.last_heartbeat_at
                    ? new Date(connection.last_heartbeat_at).toLocaleString()
                    : 'never'}
                </p>
                <button
                  type="button"
                  className={`${button} mt-3`}
                  disabled={busy}
                  onClick={() => disconnectBridge(connection)}
                >
                  <WifiOff size={13} /> Disconnect
                </button>
              </div>
            ))}
            {!bridgeConnections.length && (
              <p className="text-xs text-[#777] dark:text-[#b8bec7]">
                No Browser Agent detected yet. Install it, then reload {app.name}; authorization is automatic.
              </p>
            )}
          </div>

          <BrowserLiveConsole connections={bridgeConnections} />
          <div className="mt-5 flex flex-wrap items-end gap-3 border-t border-[#eee] dark:border-[#374151] pt-4">
            <label className="grid min-w-44 gap-1 text-xs font-semibold text-[#555] dark:text-[#b8bec7]">
              Platform
              <select
                value={bridgeProvider}
                onChange={event => setBridgeProvider(event.target.value)}
                className="h-10 rounded-lg border border-[#dedee3] dark:border-[#374151] bg-white dark:bg-cl-dark-panel px-3 text-sm"
              >
                {[...providers, { id: 'facebook', name: 'Facebook' }].map(item => (
                  <option key={item.id} value={item.id}>{item.name}</option>
                ))}
              </select>
            </label>
            <button
              type="button"
              className={darkButton}
              disabled={busy || !bridgeConnections.some(item => item.status === 'online')}
              onClick={discoverBridgeAccounts}
            >
              <RefreshCw size={14} />
              Discover accounts
            </button>
          </div>

          <div className="mt-4 divide-y divide-[#eee] dark:divide-[#374151]">
            {bridgeAccounts.map(account => (
              <div key={account.id} className="flex flex-wrap items-center justify-between gap-3 py-3">
                <div className="flex min-w-0 items-center gap-3">
                  {account.avatar_url
                    ? <img src={account.avatar_url} alt="" className="size-10 rounded-full object-cover" referrerPolicy="no-referrer" />
                    : (
                      <span className="grid size-10 place-items-center rounded-full bg-violet-50 dark:bg-violet-950/40 font-bold text-violet-700 dark:text-violet-300">
                        {(account.channel_name || account.account_name).slice(0, 1).toUpperCase()}
                      </span>
                    )}
                  <div className="min-w-0">
                    <strong className="block truncate text-sm">
                      {account.channel_name || account.account_name}
                    </strong>
                    <p className="mt-1 truncate text-[11px] capitalize text-[#777] dark:text-[#b8bec7]">
                      {account.provider} Â· {account.username || account.account_id}
                      {account.active ? ' Â· Active' : ''}
                    </p>
                  </div>
                </div>
                <div className="flex flex-wrap gap-2">
                  <button type="button" className={button} disabled={busy} onClick={() => bridgeAccountAction(account, 'verify')}>
                    <UserCheck size={14} /> Verify
                  </button>
                  <button type="button" className={button} disabled={busy} onClick={() => bridgeAccountAction(account, 'open')}>
                    <ExternalLink size={14} /> Open
                  </button>
                  <button type="button" className={button} disabled={busy} onClick={() => bridgeAccountAction(account, 'refresh')}>
                    <RefreshCw size={14} /> Reconnect
                  </button>
                  <button type="button" className={button} disabled={busy || !account.credential_id} onClick={() => renameBridgeCredential(account)}>
                    <KeyRound size={14} /> Rename
                  </button>
                  <button type="button" className={button} disabled={busy} onClick={() => removeBridgeAccount(account)} title="Remove account">
                    <Trash2 size={14} />
                  </button>
                </div>
              </div>
            ))}
            {!bridgeAccounts.length && (
              <p className="py-4 text-xs text-[#777] dark:text-[#b8bec7]">
                No Browser Bridge accounts registered.
              </p>
            )}
          </div>

          {!!bridgeJobs.length && (
            <div className="mt-4 border-t border-[#eee] dark:border-[#374151] pt-4">
              <h3 className="text-xs font-bold uppercase tracking-wide text-[#777] dark:text-[#b8bec7]">
                Recent bridge jobs
              </h3>
              <div className="mt-2 space-y-2">
                {bridgeJobs.slice(0, 5).map(job => (
                  <div key={job.job_id} className="flex items-center gap-3 text-xs">
                    {['completed'].includes(job.state)
                      ? <CheckCircle2 size={14} className="text-emerald-600" />
                      : ['failed', 'cancelled'].includes(job.state)
                        ? <X size={14} className="text-red-600" />
                        : job.state === 'cancelling'
                          ? <Pause size={14} className="text-amber-600" />
                          : <Play size={14} className="text-violet-600" />}
                    <span className="min-w-0 flex-1 truncate capitalize">
                      {job.provider} Â· {job.operation.replaceAll('_', ' ')}
                    </span>
                    <span className="text-[#777] dark:text-[#b8bec7]">
                      {job.state.replaceAll('_', ' ')} Â· {job.progress}%
                    </span>
                  </div>
                ))}
              </div>
            </div>
          )}
        </section>

        <section className={`${panel} mt-5`}>
          <div className="mb-4 flex items-center gap-2">
            <Monitor
              size={20}
              className="text-violet-600 dark:text-violet-300"
            />

            <h2 className="font-semibold">
              Browser Accounts
            </h2>
          </div>

          <p className="mb-4 text-xs leading-5 text-[#777] dark:text-[#b8bec7]">
            Chrome opens on the same Windows desktop
            that runs FastAPI. Complete login manually,
            including 2FA. The session snapshot is
            encrypted and stored in MySQL; no permanent
            Chrome profile or .pkl file is retained.
          </p>

          <div className="grid gap-3 sm:grid-cols-[1fr_1fr_auto]">
            <label className="grid gap-1 text-xs font-semibold text-[#555] dark:text-[#b8bec7]">
              Website

              <select
                value={provider}
                disabled={busy || !!capture}
                onChange={event => {
                  const next = event.target.value

                  setProvider(next)

                  setName(
                    `${
                      providers.find(p => p.id === next)?.name
                      ?? 'Account'
                    } Personal`,
                  )
                }}
                className="h-10 rounded-lg border border-[#dedee3] dark:border-[#374151] bg-white dark:bg-cl-dark-panel px-3 text-sm outline-none focus:border-violet-400"
              >
                {providers.map(p => (
                  <option
                    key={p.id}
                    value={p.id}
                  >
                    {p.name}
                  </option>
                ))}
              </select>
            </label>

            <label className="grid gap-1 text-xs font-semibold text-[#555] dark:text-[#b8bec7]">
              Connection name

              <input
                value={name}
                maxLength={160}
                disabled={busy || !!capture}
                onChange={event =>
                  setName(event.target.value)
                }
                className="h-10 rounded-lg border border-[#dedee3] dark:border-[#374151] px-3 text-sm outline-none focus:border-violet-400"
              />
            </label>

            <button
              type="button"
              disabled={
                busy ||
                !!capture ||
                !name.trim()
              }
              onClick={start}
              className={`${darkButton} self-end`}
            >
              <Plus size={15} />
              Add account
            </button>
          </div>

          {capture && (
            <div className="mt-4 flex flex-wrap items-center justify-between gap-3 rounded-xl border border-violet-200 dark:border-violet-900/70 bg-violet-50/40 dark:bg-violet-950/40 p-4">
              <div>
                <strong className="text-sm">
                  Browser open â€” {capture.name}
                </strong>

                <p className="mt-1 text-xs text-[#777] dark:text-[#b8bec7]">
                  Log in or inspect the website in Chrome
                  before saving.
                </p>
              </div>

              <div className="flex gap-2">
                <button
                  type="button"
                  disabled={busy}
                  onClick={save}
                  className={darkButton}
                >
                  {busy
                    ? (
                      <LoaderCircle
                        size={14}
                        className="animate-spin"
                      />
                    )
                    : <CheckCircle2 size={14} />
                  }

                  Save Session
                </button>

                <button
                  type="button"
                  disabled={busy}
                  onClick={close}
                  className={button}
                >
                  <X size={14} />
                  Close
                </button>
              </div>
            </div>
          )}

          <div className="mt-5 divide-y divide-[#eee]">
            {browserCredentials.length === 0 && (
              <p className="py-5 text-center text-xs text-[#4b5563] dark:text-[#999]">
                No browser accounts saved.
              </p>
            )}

            {browserCredentials.map(credential => (
              <div
                key={credential.id}
                className="flex flex-wrap items-center justify-between gap-3 py-3"
              >
                <div className="flex items-center gap-3">
                  <span className="grid size-10 place-items-center rounded-xl bg-[#f4f2fa] dark:bg-[#1f2937]">
                    <Globe2
                      size={18}
                      className="text-violet-600 dark:text-violet-300"
                    />
                  </span>

                  <div>
                    <strong className="text-sm">
                      {credential.name}
                    </strong>

                    <p className="mt-1 text-[11px] capitalize text-[#888] dark:text-[#b8bec7]">
                      {credential.provider}
                      {' Â· '}
                      Encrypted snapshot saved
                      {' Â· '}
                      Login not verified
                    </p>
                  </div>
                </div>

                <div className="flex gap-2">
                  <button
                    type="button"
                    className={button}
                    disabled={busy || !!capture}
                    onClick={() => reopen(credential)}
                  >
                    <RefreshCw size={14} />
                    Open Session
                  </button>

                  <button
                    type="button"
                    className={button}
                    disabled={busy || !!capture}
                    title="Delete connection"
                    onClick={() => remove(credential)}
                  >
                    <Trash2 size={14} />
                  </button>
                </div>
              </div>
            ))}
          </div>
        </section>

        <section className={`${panel} mt-5`}>
          <div className="mb-3 flex items-center gap-2">
            <KeyRound
              size={20}
              className="text-violet-600 dark:text-violet-300"
            />

            <h2 className="font-semibold">
              API & Local Credentials
            </h2>
          </div>

          <p className="text-xs leading-5 text-[#777] dark:text-[#b8bec7]">
            Existing Gemini, OpenAI and Ollama
            credentials remain available through the
            same backend. Secrets are never displayed here.
          </p>

          <div className="mt-3 divide-y divide-[#eee]">
            {apiCredentials.map(item => (
              <p
                key={item.id}
                className="py-2 text-xs"
              >
                <strong>{item.name}</strong>

                <span className="ml-2 text-[#4b5563] dark:text-[#999]">
                  {item.provider}
                </span>
              </p>
            ))}

            {!apiCredentials.length && (
              <p className="py-3 text-xs text-[#4b5563] dark:text-[#999]">
                No API credentials saved yet.
              </p>
            )}
          </div>
        </section>

        <section className={`${panel} mt-5`}>
          <div className="flex items-center gap-2">
            <Server
              size={19}
              className="text-[#666] dark:text-[#b8bec7]"
            />

            <h2 className="font-semibold">
              Backend
            </h2>
          </div>

          <p className="mt-3 text-xs">
            API:
            {' '}
            <span
              className={
                healthy
                  ? 'text-emerald-600 dark:text-emerald-300'
                  : 'text-[#888] dark:text-[#b8bec7]'
              }
            >
              {healthy === null
                ? 'Checkingâ€¦'
                : healthy
                  ? 'Online'
                  : 'Offline'}
            </span>
          </p>

          <a
            href="/api/v1/health"
            target="_blank"
            rel="noreferrer"
            className="mt-2 inline-flex items-center gap-2 text-xs text-violet-700 dark:text-violet-300"
          >
            <ExternalLink size={14} />
            Open health endpoint
          </a>
        </section>
      </main>
    </div>
  )
}

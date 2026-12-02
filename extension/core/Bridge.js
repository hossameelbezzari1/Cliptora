import { AccountManager } from './AccountManager.js'
import { CommandExecutor } from './CommandExecutor.js'
import { capabilities } from './CommandRegistry.js'

const DEFAULT_SERVER = 'http://localhost:8100'
const SERVER_CANDIDATES = [
  'http://localhost:8100', 'http://127.0.0.1:8100',
  'http://localhost:8000', 'http://127.0.0.1:8000',
]

function bytesToHex(bytes) {
  return [...new Uint8Array(bytes)].map(value => value.toString(16).padStart(2, '0')).join('')
}

async function hmac(secret, message) {
  const encoder = new TextEncoder()
  const key = await crypto.subtle.importKey(
    'raw', encoder.encode(secret), { name: 'HMAC', hash: 'SHA-256' }, false, ['sign'],
  )
  return bytesToHex(await crypto.subtle.sign('HMAC', key, encoder.encode(message)))
}

function nonce() {
  return bytesToHex(crypto.getRandomValues(new Uint8Array(18)))
}

export class Bridge {
  constructor(events, queue) {
    this.events = events
    this.queue = queue
    this.socket = null
    this.reconnectAttempt = 0
    this.accounts = new AccountManager(events)
    this.commands = new CommandExecutor(events, this)
  }

  async setStatus(status, error = '') {
    await chrome.storage.local.set({
      connectionStatus: status,
      connectionError: error,
      connectionStatusAt: new Date().toISOString(),
    })
    await this.events.emit(`connection_${status}`, error ? { error } : {})
  }

  async installation() {
    return (await this.config()).installationId
  }

  async serverCandidates(preferred = '') {
    const stored = await chrome.storage.local.get(['serverAddress'])
    return [...new Set([preferred, stored.serverAddress, ...SERVER_CANDIDATES].filter(Boolean)
      .map(value => String(value).replace(/\/$/, '')))]
  }

  async probeServer(serverAddress) {
    const controller = new AbortController()
    const timer = setTimeout(() => controller.abort(), 1800)
    try {
      const response = await fetch(`${serverAddress}/api/v1/health`, {
        method: 'GET', cache: 'no-store', signal: controller.signal,
      })
      const body = await response.json().catch(() => ({}))
      return response.ok && body?.service === 'cliptora-api'
    } catch (_) {
      return false
    } finally {
      clearTimeout(timer)
    }
  }

  async discoverServer(preferred = '') {
    await this.setStatus('detecting_backend')
    for (const candidate of await this.serverCandidates(preferred)) {
      if (await this.probeServer(candidate)) {
        await chrome.storage.local.set({ serverAddress: candidate, backendDetectedAt: new Date().toISOString() })
        return candidate
      }
    }
    throw new Error('Local CLIPTORA backend was not found')
  }

  async autoAuthorize(message, senderOrigin) {
    if (!message || message.extensionId !== chrome.runtime.id || message.pageOrigin !== senderOrigin) {
      throw new Error('Automatic authorization origin mismatch')
    }
    const config = await this.config()
    if (message.installationId !== config.installationId) {
      throw new Error('Automatic authorization installation mismatch')
    }
    await this.setStatus('connecting')
    let lastError = new Error('Local CLIPTORA backend was not found')
    for (const candidate of await this.serverCandidates()) {
      if (!(await this.probeServer(candidate))) continue
      try {
        const response = await fetch(`${candidate}/api/v1/browser-bridge/auto-pair`, {
          method: 'POST', headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({
            ticket: message.ticket,
            installation_id: config.installationId,
            extension_id: chrome.runtime.id,
            page_origin: senderOrigin,
            page_nonce: message.pageNonce,
            name: 'CLIPTORA Browser Bridge',
            extension_version: chrome.runtime.getManifest().version,
            browser_name: navigator.userAgent.includes('Edg/') ? 'edge' : 'chrome',
          }),
        })
        const result = await response.json().catch(() => ({}))
        if (!response.ok) {
          lastError = new Error(result.detail || 'Automatic authorization failed')
          continue
        }
        await chrome.storage.local.set({
          serverAddress: candidate, connectionId: result.connection_id,
          pairingSecret: result.pairing_secret, paired: true,
          authorizationMode: 'automatic', authorizedPageOrigin: senderOrigin,
        })
        await this.events.emit('auto_authorized', { connectionId: result.connection_id })
        await this.start(true)
        return { ok: true, status: 'connecting', connectionId: result.connection_id }
      } catch (error) {
        lastError = error instanceof Error ? error : new Error(String(error))
      }
    }
    await this.setStatus('authorization_required', lastError.message)
    throw lastError
  }

  async config() {
    const stored = await chrome.storage.local.get([
      'serverAddress', 'connectionId', 'pairingSecret', 'installationId', 'paused',
    ])
    if (!stored.installationId) {
      stored.installationId = crypto.randomUUID()
      await chrome.storage.local.set({ installationId: stored.installationId })
    }
    return { serverAddress: stored.serverAddress || DEFAULT_SERVER, ...stored }
  }

  async pair(code, serverAddress = DEFAULT_SERVER) {
    const config = await this.config()
    const response = await fetch(`${serverAddress.replace(/\/$/, '')}/api/v1/browser-bridge/pair`, {
      method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        code, installation_id: config.installationId,
        name: 'CLIPTORA Browser Bridge', extension_version: chrome.runtime.getManifest().version,
        browser_name: navigator.userAgent.includes('Edg/') ? 'edge' : 'chrome',
      }),
    })
    const result = await response.json().catch(() => ({}))
    if (!response.ok) throw new Error(result.detail || 'Pairing failed')
    await chrome.storage.local.set({
      serverAddress, connectionId: result.connection_id,
      pairingSecret: result.pairing_secret, paired: true,
    })
    await this.events.emit('paired', { connectionId: result.connection_id })
    await this.start(true)
    return { ok: true }
  }

  async start(force = false) {
    const config = await this.config()
    if (!config.connectionId || !config.pairingSecret) {
      try {
        await this.discoverServer(config.serverAddress)
        await this.setStatus('authorization_required')
      } catch (error) {
        await this.setStatus('offline', String(error?.message || error))
      }
      return
    }
    if (!force && this.socket && [WebSocket.OPEN, WebSocket.CONNECTING].includes(this.socket.readyState)) return
    if (force && this.socket) this.socket.close(1000, 'Refreshing secure connection')
    await this.setStatus(this.reconnectAttempt ? 'reconnecting' : 'connecting')
    const timestamp = Math.floor(Date.now() / 1000)
    const oneNonce = nonce()
    const signature = await hmac(
      config.pairingSecret, `${config.connectionId}:${timestamp}:${oneNonce}`,
    )
    const wsBase = config.serverAddress.replace(/^http/, 'ws').replace(/\/$/, '')
    const params = new URLSearchParams({
      connection_id: config.connectionId, timestamp: String(timestamp),
      nonce: oneNonce, signature,
    })
    this.socket = new WebSocket(`${wsBase}/api/v1/browser-bridge/ws?${params}`)
    this.socket.onopen = async () => {
      this.reconnectAttempt = 0
      await chrome.storage.local.set({ connectionStatus: 'connected', lastConnectedAt: new Date().toISOString() })
      await this.events.emit('connected')
      await this.queue.replayResults()
      await this.commands.replay()
      this.heartbeat()
      void this.autoDiscoverAccounts()
    }
    this.socket.onmessage = event => this.onMessage(event)
    this.socket.onclose = event => this.scheduleReconnect(event)
    this.socket.onerror = () => this.socket?.close()
    chrome.alarms.create('cliptora-bridge-heartbeat', { periodInMinutes: 0.5 })
  }

  async scheduleReconnect(event) {
    if (event?.code === 4401) {
      await this.setStatus('authorization_required', 'Stored Browser Bridge authorization was rejected')
      return
    }
    this.reconnectAttempt += 1
    await this.setStatus('reconnecting')
    await this.events.emit('disconnected')
    const seconds = Math.min(60, Math.max(3, 2 ** Math.min(this.reconnectAttempt, 6)))
    chrome.alarms.create('cliptora-bridge-reconnect', { delayInMinutes: seconds / 60 })
  }

  async heartbeat() {
    if (this.socket?.readyState === WebSocket.OPEN) {
      this.send({ type: 'heartbeat', at: Date.now() })
    } else {
      await this.start()
    }
  }

  send(payload) {
    if (this.socket?.readyState !== WebSocket.OPEN) return false
    this.socket.send(JSON.stringify(payload))
    return true
  }

  async onMessage(event) {
    let message
    try { message = JSON.parse(event.data) } catch (_) { return }
    if (message.type === 'job') await this.queue.enqueue(message)
    if (message.type === 'cancel_job') await this.queue.cancel(message.job_id)
    if (message.type === 'job_result_ack') await this.queue.acknowledge(message.job_id)
    if (message.type === 'connected' && message.negotiate_capabilities) this.send(capabilities())
    if (message.type === 'browser_command') await this.commands.handle(message)
    if (message.type === 'browser_command_sequence') await this.commands.handleSequence(message)
    if (message.type === 'cancel_browser_command') this.commands.cancel(message.command_id)
    if (message.type === 'browser_command_result_ack') await this.commands.acknowledge(message.command_id)
    if (message.type === 'heartbeat_ack') {
      await chrome.storage.local.set({ lastHeartbeatAt: new Date().toISOString() })
    }
  }

  async discover(provider) {
    const accounts = await this.accounts.discover(provider)
    this.send({ type: 'accounts', provider, accounts })
    return accounts
  }

  async autoDiscoverAccounts() {
    const state = await chrome.storage.local.get(['lastAccountDiscoveryAt', 'accounts'])
    const last = Date.parse(state.lastAccountDiscoveryAt || '') || 0
    if (Array.isArray(state.accounts) && state.accounts.length && Date.now() - last < 15 * 60 * 1000) return
    for (const provider of ['youtube', 'tiktok', 'instagram', 'facebook']) {
      try { await this.discover(provider) } catch (error) {
        await this.events.emit('account_discovery_skipped', { provider, error: String(error?.message || error) })
      }
    }
    await chrome.storage.local.set({ lastAccountDiscoveryAt: new Date().toISOString() })
  }

  async disconnect() {
    this.socket?.close(1000, 'User disconnected')
    this.socket = null
    await chrome.storage.local.set({ connectionStatus: 'disconnected' })
  }

  async unpair() {
    await this.disconnect()
    await chrome.storage.local.remove(['connectionId', 'pairingSecret', 'paired'])
  }

  async handlePopupMessage(message) {
    if (!message || typeof message.type !== 'string') throw new Error('Invalid message')
    if (message.type === 'status') return { ok: true, ...(await chrome.storage.local.get(null)) }
    if (message.type === 'pair') return this.pair(message.code, message.serverAddress || DEFAULT_SERVER)
    if (message.type === 'connect') { await this.start(true); return { ok: true } }
    if (message.type === 'disconnect') { await this.disconnect(); return { ok: true } }
    if (message.type === 'unpair') { await this.unpair(); return { ok: true } }
    if (message.type === 'discover') return { ok: true, accounts: await this.discover(message.provider) }
    if (message.type === 'pause') { await this.queue.pause(); return { ok: true } }
    if (message.type === 'resume') { await this.queue.resume(); return { ok: true } }
    if (message.type === 'cancel') { await this.queue.cancelCurrent(); return { ok: true } }
    if (message.type === 'open_cliptora') {
      const config = await this.config(); await chrome.tabs.create({ url: `${config.serverAddress.replace(':8100', ':5173')}/settings` }); return { ok: true }
    }
    if (message.type === 'open_platform') { await this.accounts.open(message.provider); return { ok: true } }
    throw new Error('Unsupported popup action')
  }
}


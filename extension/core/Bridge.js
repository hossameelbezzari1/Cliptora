import { parse, catalog, serialize } from '../macro/CML.js'
import { CommandExecutor } from './CommandExecutor.js'
import { capabilities } from './CommandRegistry.js'
import { RecorderManager } from './RecorderManager.js'
import { PickleManager } from './PickleManager.js'

const DEFAULT_SERVER = 'http://localhost:8100'

const DISCOVERY_PORTS = [
    8100,
    8101,
    8000,
    ...Array.from({ length: 21 }, (_, index) => 8090 + index)
]

const SERVER_CANDIDATES = [
    ...new Set(
        DISCOVERY_PORTS.flatMap(port => [
            `http://localhost:${port}`,
            `http://127.0.0.1:${port}`,
        ])
    )
]

function bytesToHex(bytes) {
    return [...new Uint8Array(bytes)]
        .map(value => value.toString(16).padStart(2, '0'))
        .join('')
}

async function hmac(secret, message) {
    const encoder = new TextEncoder()

    const key = await crypto.subtle.importKey(
        'raw',
        encoder.encode(secret),
        {
            name: 'HMAC',
            hash: 'SHA-256'
        },
        false,
        ['sign']
    )

    return bytesToHex(
        await crypto.subtle.sign(
            'HMAC',
            key,
            encoder.encode(message)
        )
    )
}

function nonce() {
    return bytesToHex(
        crypto.getRandomValues(new Uint8Array(18))
    )
}

function secureServerAddress(value) {
    const url = new URL(String(value || DEFAULT_SERVER))

    const loopback = [
        'localhost',
        '127.0.0.1',
        '[::1]'
    ].includes(url.hostname)

    if (
        url.username ||
        url.password ||
        (!loopback && url.protocol !== 'https:') ||
        (loopback && !['http:', 'https:'].includes(url.protocol))
    ) {
        throw new Error(
            'Remote Browser Agent backends require HTTPS; HTTP is limited to loopback'
        )
    }

    return url.origin
}

export class Bridge {

    constructor(events, queue) {
        this.events = events
        this.queue = queue

        this.socket = null
        this.reconnectAttempt = 0
        this.socketGeneration = 0
        this.reconnectEnabled = true

        this.commands = new CommandExecutor(events, this)

        this.recorder = new RecorderManager(
            events,
            this,
            this.commands.sessions
        )

        this.pickle = new PickleManager(this)
    }

    async setStatus(status, error = '') {
        await chrome.storage.local.set({
            connectionStatus: status,
            connectionError: error,
            connectionStatusAt: new Date().toISOString(),
        })

        await this.events.emit(
            `connection_${status}`,
            error ? { error } : {}
        )
    }

    async installation() {
        return (await this.config()).installationId
    }

    async serverCandidates(preferred = '') {
        const stored = await chrome.storage.local.get([
            'serverAddress'
        ])

        return [
            ...new Set(
                [
                    preferred,
                    stored.serverAddress,
                    ...SERVER_CANDIDATES
                ]
                    .filter(Boolean)
                    .map(value => String(value).replace(/\/$/, ''))
            )
        ]
    }

    async probeServer(serverAddress) {
        const controller = new AbortController()

        const timer = setTimeout(
            () => controller.abort(),
            1800
        )

        try {
            const response = await fetch(
                `${serverAddress}/api/v1/health`,
                {
                    method: 'GET',
                    cache: 'no-store',
                    signal: controller.signal,
                }
            )

            const body = await response.json().catch(() => ({}))

            return (
                response.ok &&
                body?.service === 'cliptora-api'
            )

        } catch (_) {
            return false

        } finally {
            clearTimeout(timer)
        }
    }

    async discoverServer(preferred = '') {
        await this.setStatus('detecting_backend')

        const candidates = await this.serverCandidates(preferred)

        for (let index = 0; index < candidates.length; index += 8) {
            const batch = candidates.slice(index, index + 8)

            const checks = await Promise.all(
                batch.map(async candidate => ({
                    candidate,
                    valid: await this.probeServer(candidate)
                }))
            )

            const match = checks.find(item => item.valid)

            if (match) {
                await chrome.storage.local.set({
                    serverAddress: match.candidate,
                    backendDetectedAt: new Date().toISOString()
                })

                return match.candidate
            }
        }

        throw new Error(
            'Local CLIPTORA backend was not found'
        )
    }

    async autoAuthorize(message, senderOrigin) {
        if (
            !message ||
            message.extensionId !== chrome.runtime.id ||
            message.pageOrigin !== senderOrigin
        ) {
            throw new Error(
                'Automatic authorization origin mismatch'
            )
        }

        const config = await this.config()

        if (message.installationId !== config.installationId) {
            throw new Error(
                'Automatic authorization installation mismatch'
            )
        }

        await this.setStatus('connecting')

        let lastError = new Error(
            'Local CLIPTORA backend was not found'
        )

        let preferred = ''

        if (message.serverAddress) {
            const supplied = new URL(
                String(message.serverAddress)
            )

            if (
                supplied.protocol !== 'http:' ||
                !['localhost', '127.0.0.1'].includes(supplied.hostname) ||
                supplied.username ||
                supplied.password
            ) {
                throw new Error(
                    'Automatic authorization backend is not a local CLIPTORA server'
                )
            }

            preferred = supplied.origin
        }

        for (const candidate of await this.serverCandidates(preferred)) {

            if (!(await this.probeServer(candidate))) {
                continue
            }

            try {
                const response = await fetch(
                    `${candidate}/api/v1/browser-bridge/auto-pair`,
                    {
                        method: 'POST',

                        headers: {
                            'Content-Type': 'application/json'
                        },

                        body: JSON.stringify({
                            ticket: message.ticket,
                            installation_id: config.installationId,
                            extension_id: chrome.runtime.id,
                            page_origin: senderOrigin,
                            page_nonce: message.pageNonce,
                            name: 'CLIPTORA Browser Bridge',
                            extension_version: chrome.runtime.getManifest().version,
                            browser_name: navigator.userAgent.includes('Edg/')
                                ? 'edge'
                                : 'chrome',
                        })
                    }
                )

                const result = await response.json().catch(() => ({}))

                if (!response.ok) {
                    lastError = new Error(
                        result.detail || 'Automatic authorization failed'
                    )

                    continue
                }

                await chrome.storage.local.set({
                    serverAddress: candidate,
                    connectionId: result.connection_id,
                    pairingSecret: result.pairing_secret,
                    paired: true,
                    authorizationMode: 'automatic',
                    authorizedPageOrigin: senderOrigin,
                })

                await this.events.emit(
                    'auto_authorized',
                    {
                        connectionId: result.connection_id
                    }
                )

                await this.start(true)

                return {
                    ok: true,
                    status: 'connecting',
                    connectionId: result.connection_id
                }

            } catch (error) {
                lastError = error instanceof Error
                    ? error
                    : new Error(String(error))
            }
        }

        await this.setStatus(
            'authorization_required',
            lastError.message
        )

        throw lastError
    }

    async config() {
        const stored = await chrome.storage.local.get([
            'serverAddress',
            'connectionId',
            'pairingSecret',
            'installationId',
            'paused',
        ])

        if (!stored.installationId) {
            stored.installationId = crypto.randomUUID()

            await chrome.storage.local.set({
                installationId: stored.installationId
            })
        }

        return {
            serverAddress: stored.serverAddress || DEFAULT_SERVER,
            ...stored
        }
    }

    async pair(code, serverAddress = DEFAULT_SERVER) {
        serverAddress = secureServerAddress(serverAddress)

        const config = await this.config()

        const response = await fetch(
            `${serverAddress.replace(/\/$/, '')}/api/v1/browser-bridge/pair`,
            {
                method: 'POST',

                headers: {
                    'Content-Type': 'application/json'
                },

                body: JSON.stringify({
                    code,
                    installation_id: config.installationId,
                    name: 'CLIPTORA Browser Bridge',
                    extension_version: chrome.runtime.getManifest().version,
                    browser_name: navigator.userAgent.includes('Edg/')
                        ? 'edge'
                        : 'chrome',
                })
            }
        )

        const result = await response.json().catch(() => ({}))

        if (!response.ok) {
            throw new Error(
                result.detail || 'Pairing failed'
            )
        }

        await chrome.storage.local.set({
            serverAddress,
            connectionId: result.connection_id,
            pairingSecret: result.pairing_secret,
            paired: true,
        })

        await this.events.emit(
            'paired',
            {
                connectionId: result.connection_id
            }
        )

        await this.start(true)

        return { ok: true }
    }

    async start(force = false) {
        if (force) {
            this.reconnectEnabled = true
        }

        if (!this.reconnectEnabled) return

        const config = await this.config()

        if (!config.connectionId || !config.pairingSecret) {
            try {
                await this.discoverServer(config.serverAddress)
                await this.setStatus('authorization_required')

            } catch (error) {
                await this.setStatus(
                    'offline',
                    String(error?.message || error)
                )
            }

            return
        }

        if (
            !force &&
            this.socket &&
            [WebSocket.OPEN, WebSocket.CONNECTING]
                .includes(this.socket.readyState)
        ) {
            return
        }

        if (force && this.socket) {
            this.socket.onclose = null

            this.socket.close(
                1000,
                'Refreshing secure connection'
            )

            this.socket = null
        }

        await this.setStatus(
            this.reconnectAttempt
                ? 'reconnecting'
                : 'connecting'
        )

        const timestamp = Math.floor(Date.now() / 1000)
        const oneNonce = nonce()

        const signature = await hmac(
            config.pairingSecret,
            `${config.connectionId}:${timestamp}:${oneNonce}`
        )

        const wsBase = secureServerAddress(config.serverAddress)
            .replace(/^http/, 'ws')
            .replace(/\/$/, '')

        const params = new URLSearchParams({
            connection_id: config.connectionId,
            timestamp: String(timestamp),
            nonce: oneNonce,
            signature,
        })

        const generation = ++this.socketGeneration

        const socket = new WebSocket(
            `${wsBase}/api/v1/browser-bridge/ws?${params}`
        )

        this.socket = socket

        socket.onopen = async () => {

            if (
                generation !== this.socketGeneration ||
                socket !== this.socket
            ) return

            this.reconnectAttempt = 0

            await chrome.storage.local.set({
                connectionStatus: 'connected',
                lastConnectedAt: new Date().toISOString()
            })

            await this.events.emit('connected')

            await this.queue.replayResults()

            await this.commands.replay()

            this.heartbeat()
        }

        socket.onmessage = event => {
            if (
                generation === this.socketGeneration &&
                socket === this.socket
            ) {
                void this.onMessage(event)
            }
        }

        socket.onclose = event => {
            if (
                generation === this.socketGeneration &&
                socket === this.socket
            ) {
                void this.scheduleReconnect(event)
            }
        }

        socket.onerror = () => {
            if (generation === this.socketGeneration) {
                socket.close()
            }
        }

        chrome.alarms.create(
            'cliptora-bridge-heartbeat',
            {
                periodInMinutes: 0.5
            }
        )
    }

    async scheduleReconnect(event) {
        this.socket = null

        if (!this.reconnectEnabled) return

        if (event?.code === 4401) {
            await this.setStatus(
                'authorization_required',
                'Stored Browser Bridge authorization was rejected'
            )

            return
        }

        this.reconnectAttempt += 1

        if (this.reconnectAttempt > 12) {
            await this.setStatus(
                'offline',
                'Reconnect limit reached'
            )

            return
        }

        await this.setStatus('reconnecting')

        await this.events.emit('disconnected')

        const seconds = Math.min(
            60,
            Math.max(
                3,
                2 ** Math.min(this.reconnectAttempt, 6)
            )
        )

        chrome.alarms.create(
            'cliptora-bridge-reconnect',
            {
                delayInMinutes: seconds / 60
            }
        )
    }

    async heartbeat() {
        if (this.socket?.readyState === WebSocket.OPEN) {
            this.send({
                type: 'heartbeat',
                at: Date.now()
            })

        } else if (this.reconnectEnabled) {
            await this.start()
        }
    }

    send(payload) {
        if (this.socket?.readyState !== WebSocket.OPEN) {
            return false
        }

        this.socket.send(JSON.stringify(payload))

        return true
    }

    async onMessage(event) {
        let message

        try {
            message = JSON.parse(event.data)
        } catch (_) {
            return
        }

        if (!message || typeof message !== 'object') {
            return
        }

        if (message.type === 'pickle_export_result') {
            await this.pickle.handleResult(message)
            return
        }

        if (message.type === 'job') {
            await this.queue.enqueue(message)
        }

        if (message.type === 'cancel_job') {
            await this.queue.cancel(message.job_id)
        }

        if (message.type === 'job_result_ack') {
            await this.queue.acknowledge(message.job_id)
        }

        if (
            message.type === 'connected' &&
            message.negotiate_capabilities
        ) {
            this.send(capabilities())
        }

        if (message.type === 'browser_command') {
            await this.commands.handle(message)
        }

        if (message.type === 'browser_command_sequence') {
            await this.commands.handleSequence(message)
        }

        if (message.type === 'cancel_browser_command') {
            this.commands.cancel(message.command_id)
        }

        if (message.type === 'pause_browser_session') {
            await this.commands.sessions.pause(
                String(message.session_id || '')
            )
        }

        if (message.type === 'resume_browser_session') {
            await this.commands.sessions.resume(
                String(message.session_id || '')
            )
        }

        if (message.type === 'browser_command_result_ack') {
            await this.commands.acknowledge(message.command_id)
        }

        if (message.type === 'heartbeat_ack') {
            await chrome.storage.local.set({
                lastHeartbeatAt: new Date().toISOString()
            })
        }
    }

    async disconnect() {
        this.reconnectEnabled = false
        this.socketGeneration += 1

        await chrome.alarms.clear(
            'cliptora-bridge-reconnect'
        )

        await chrome.alarms.clear(
            'cliptora-bridge-heartbeat'
        )

        if (this.socket) {
            this.socket.onclose = null

            this.socket.close(
                1000,
                'User disconnected'
            )
        }

        this.socket = null

        await chrome.storage.local.set({
            connectionStatus: 'disconnected'
        })
    }

    async unpair() {
        await this.disconnect()

        await chrome.storage.local.remove([
            'connectionId',
            'pairingSecret',
            'paired'
        ])
    }

    async handlePopupMessage(message) {

        if (!message || typeof message.type !== 'string') {
            throw new Error('Invalid message')
        }

        if (message.type === 'pickle_current_tab') {
            return {
                ok: true,
                tab: await this.pickle.currentTab()
            }
        }

        if (message.type === 'pickle_export') {
            return await this.pickle.export(message)
        }

        if (message.type === 'status') {
            const state = await chrome.storage.local.get(null)

            const {
                pairingSecret: _secret,
                commandResults: _results,
                pickleExports: _pickleExports,
                ...safe
            } = state

            await this.commands.sessions.load()

            const sessions = [
                ...this.commands.sessions.sessions.values()
            ].map(session => ({
                session_id: session.sessionId,
                tab_ids: [...session.tabIds],
                authorized_hosts: [...session.authorizedHosts],
                state: session.state,
                running_command: session.runningCommand
            }))

            return {
                ok: true,
                ...safe,
                paired: Boolean(
                    state.connectionId && state.pairingSecret
                ),
                protocolVersion: '2.0',
                extensionVersion: chrome.runtime.getManifest().version,
                capabilities: capabilities(),
                sessions,
                runningCommands: this.commands.running.size
            }
        }

        if (message.type === 'pair') {
            return this.pair(
                message.code,
                message.serverAddress || DEFAULT_SERVER
            )
        }

        if (message.type === 'connect') {
            this.reconnectEnabled = true
            this.reconnectAttempt = 0

            await this.start(true)

            return { ok: true }
        }

        if (message.type === 'disconnect') {
            await this.disconnect()
            return { ok: true }
        }

        if (message.type === 'unpair') {
            await this.unpair()
            return { ok: true }
        }

        if (message.type === 'pause') {
            await this.queue.pause()
            return { ok: true }
        }

        if (message.type === 'resume') {
            await this.queue.resume()
            return { ok: true }
        }

        if (message.type === 'cancel') {
            await this.queue.cancelCurrent()
            return { ok: true }
        }

        if (message.type === 'macro_catalog') {
            return {
                ok: true,
                commands: catalog()
            }
        }

        if (message.type === 'macro_recording') {
            return {
                ok: true,
                source: serialize(
                    (await this.recorder.status()).commands
                )
            }
        }

        if (message.type === 'macro_validate') {
            return {
                ok: true,
                inputs: parse(message.source).inputs
            }
        }

        if (message.type === 'macro_cancel') {
            this.commands.cancel(
                String(message.command_id || '')
            )

            return { ok: true }
        }

        if (message.type === 'macro_run') {
            await this.commands.sessions.load()

            const session = this.commands.sessions.sessions.get(
                String(message.session_id || '')
            )

            const config = await this.config()

            if (
                !session ||
                !config.connectionId ||
                session.connectionId !== config.connectionId ||
                session.state === 'closed'
            ) {
                throw new Error(
                    'Select an authorized active session'
                )
            }

            if ((await this.recorder.status()).status !== 'stopped') {
                throw new Error(
                    'Stop recording before running a macro'
                )
            }

            const result = await this.commands.handle({
                type: 'browser_command',
                protocol_version: '2.0',

                command_id: String(
                    message.command_id || crypto.randomUUID()
                ),

                session_id: session.sessionId,
                allowed_hosts: [...session.authorizedHosts],
                command: 'macro_run',

                parameters: {
                    source: message.source,
                    inputs: message.inputs || {}
                },

                timeout_ms: 600000
            })

            if (result?.status !== 'completed') {
                throw new Error(
                    result?.error?.message ||
                    'Macro did not complete'
                )
            }

            return {
                ok: true,
                result: result.result
            }
        }

        if (message.type === 'recorder_status') {
            return {
                ok: true,
                recording: await this.recorder.status()
            }
        }

        if (message.type === 'recorder_start') {
            return {
                ok: true,

                recording: await this.recorder.start(
                    String(message.session_id || '')
                )
            }
        }

        if (message.type === 'recorder_pause') {
            return {
                ok: true,
                recording: await this.recorder.pause()
            }
        }

        if (message.type === 'recorder_resume') {
            return {
                ok: true,
                recording: await this.recorder.resume()
            }
        }

        if (message.type === 'recorder_stop') {
            return {
                ok: true,
                recording: await this.recorder.stop()
            }
        }

        if (message.type === 'recorder_import') {
            return {
                ok: true,

                recording: await this.recorder.import(
                    message.commands
                )
            }
        }

        if (message.type === 'recorder_send') {
            const recording = await this.recorder.status()

            const commands = recording.commands.slice(-200)

            const payload = {
                type: 'browser_recording',
                protocol_version: '2.0',
                session_id: recording.session_id,
                command_count: commands.length,
                commands
            }

            if (JSON.stringify(payload).length > 96000) {
                throw new Error(
                    'Recording is too large to send; export it locally instead'
                )
            }

            if (!this.send(payload)) {
                throw new Error(
                    'Browser Agent is not connected'
                )
            }

            return { ok: true }
        }

        if (message.type === 'recorder_replay') {
            const recording = await this.recorder.status()

            await this.commands.sessions.load()

            const session = this.commands.sessions.sessions.get(
                String(
                    message.session_id ||
                    recording.session_id ||
                    ''
                )
            )

            if (!session) {
                throw new Error(
                    'Recorded session is unavailable'
                )
            }

            for (const [index, row] of recording.commands.entries()) {
                await this.commands.handle({
                    type: 'browser_command',
                    protocol_version: '2.0',

                    command_id: `replay_${Date.now()}_${index}`,

                    session_id: session.sessionId,
                    command: row.command,
                    parameters: row.parameters || {},
                    allowed_hosts: [...session.authorizedHosts],
                    timeout_ms: 30000
                })
            }

            return { ok: true }
        }

        if (message.type === 'cookie_metadata') {
            return {
                ok: true,

                cookies: await this.commands.cookies.metadata(
                    String(message.domain || '')
                )
            }
        }

        if (message.type === 'cookie_authorize') {
            return {
                ok: true,

                confirmation_token: this.commands.cookies.authorize(
                    String(message.domain || ''),
                    String(message.operation || '')
                )
            }
        }

        if (message.type === 'cookie_export_local') {
            return {
                ok: true,

                cookies: await this.commands.cookies.exportLocal(
                    String(message.domain || '')
                )
            }
        }

        if (message.type === 'cookie_import_local') {
            return {
                ok: true,

                imported: await this.commands.cookies.importLocal(
                    String(message.domain || ''),
                    message.cookies
                )
            }
        }

        if (message.type === 'cookie_clear_local') {
            const domain = String(message.domain || '')
                .trim()
                .toLowerCase()

            const token = this.commands.cookies.authorize(
                domain,
                'clear'
            )

            return {
                ok: true,

                result: await this.commands.cookies.command(
                    'cookies_clear',
                    {
                        domain,
                        confirmation_token: token
                    },
                    {
                        allowedHosts: [domain]
                    }
                )
            }
        }

        if (message.type === 'open_cliptora') {
            const stored = await chrome.storage.local.get([
                'authorizedPageOrigin'
            ])

            const config = await this.config()

            await chrome.tabs.create({
                url: `${stored.authorizedPageOrigin || config.serverAddress}/settings`
            })

            return { ok: true }
        }

        throw new Error('Unsupported popup action')
    }
}

import { FRAME_COMMANDS, executeFrame, assertFrame } from './FrameManager.js'
import { waitForNavigation } from './NavigationManager.js'
import { captureScreenshot } from './ScreenshotManager.js'
import { executeInPage } from './PageExecutor.js'
import { STORAGE_COMMANDS } from '../commands/Storage.js'
import { StorageManager } from './StorageManager.js'
import { VARIABLE_COMMANDS } from '../commands/Variables.js'
import { VariableManager } from './VariableManager.js'
import { executeRecorder, RECORDER_COMMANDS } from '../commands/Recorder.js'
import { runCML } from '../macro/CML.js'
import { LOGIC_COMMANDS, executeLogic } from '../commands/Logic.js'
import { WAIT_COMMANDS, executeWait } from '../commands/Wait.js'
import { DIAGNOSTIC_COMMANDS, executeDiagnostics } from '../commands/Diagnostics.js'
import { capabilities } from './CommandRegistry.js'
import { validateCommand } from './CommandRegistry.js'
import { TabManager } from './TabManager.js'
import { BROWSER_COMMANDS, executeBrowser } from '../commands/Browser.js'
import { ELEMENT_COMMANDS } from '../commands/Element.js'
import { KEYBOARD_COMMANDS } from '../commands/Keyboard.js'
import { MOUSE_COMMANDS, executeMouse } from '../commands/Mouse.js'
import { PAGE_COMMANDS } from '../commands/Page.js'
import { MEDIA_COMMANDS, executeMedia } from '../commands/Media.js'
import { ACCOUNT_COMMANDS, executeAccount } from '../commands/Account.js'
import { SessionManager } from './SessionManager.js'
import { CookieManager } from './CookieManager.js'

export class CommandExecutor {
  constructor(events, bridge) {
    this.events = events; this.bridge = bridge; this.tabs = new TabManager(); this.running = new Map()
    this.sessions = new SessionManager(events, bridge); this.cookies = new CookieManager(); this.storage = new StorageManager(this.cookies); this.variables = new VariableManager(); this.sessionQueues = new Map(); this.maxPendingPerSession = 100
  }

  async results() { const data = await chrome.storage.local.get(['commandResults']); return Array.isArray(data.commandResults) ? data.commandResults : [] }
  async storeResult(result) { const items = await this.results(); const index = items.findIndex(row => row.command_id === result.command_id); if (index >= 0) items[index] = result; else items.push(result); await chrome.storage.local.set({ commandResults: items.slice(-500) }) }
  async acknowledge(commandId) { const items = await this.results(); const row = items.find(item => item.command_id === commandId); if (row) row.acknowledged = true; await chrome.storage.local.set({ commandResults: items.slice(-500) }) }
  async replay() { for (const row of await this.results()) if (!row.acknowledged) this.bridge.send(row) }
  cancel(commandId) {
    this.running.get(commandId)?.abort()
    for (const session of this.sessions.sessions.values()) if (session.runningCommand === commandId) void this.sessions.setExecution(session, { cancellationRequested: true })
  }

  async handle(raw) {
    let message
    try { message = validateCommand(raw) } catch (error) { return this.sendError(raw, error) }
    const pending = this.sessionQueues.get(message.session_id)?.pending || 0
    if (pending >= this.maxPendingPerSession) return this.sendError(message, Object.assign(new Error('Session command queue is full'), { code: 'queue_full' }))
    const previous = this.sessionQueues.get(message.session_id)?.promise || Promise.resolve()
    const entry = { pending: pending + 1, promise: null }
    entry.promise = previous.catch(() => {}).then(() => this.runCommand(message)).finally(() => {
      const current = this.sessionQueues.get(message.session_id)
      if (current === entry) this.sessionQueues.delete(message.session_id)
    })
    this.sessionQueues.set(message.session_id, entry)
    return entry.promise
  }

  async runCommand(message) {
    const prior = (await this.results()).find(row => row.command_id === message.command_id)
    if (prior) { this.bridge.send(prior); return prior }
    if (this.running.has(message.command_id)) { this.bridge.send({ type: 'browser_command_ack', command_id: message.command_id, duplicate: true }); return }
    this.bridge.send({ type: 'browser_command_ack', command_id: message.command_id, job_id: message.job_id, session_id: message.session_id })
    this.bridge.send({ type: 'browser_command_progress', command_id: message.command_id, progress: 1, message: `Executing ${message.command}` })
    const controller = new AbortController(); this.running.set(message.command_id, controller)
    const started = performance.now()
    let session, timer
    try {
      const config = await this.bridge.config()
      session = await this.sessions.ensure(message.session_id, config.connectionId, message.allowed_hosts)
      await this.sessions.setExecution(session, { runningCommand: message.command_id, cancellationRequested: false })
      await this.sessions.emit('command_started', session, { command_id: message.command_id, command: message.command })
      const result = await Promise.race([
        this.execute(message, controller.signal, session, config.connectionId),
        new Promise((_, reject) => { timer = setTimeout(() => { controller.abort(); reject(Object.assign(new Error('Browser command timed out'), { code: 'timeout' })) }, message.timeout_ms) }),
      ])
      if (controller.signal.aborted) throw Object.assign(new Error('Browser command cancelled'), { code: 'cancelled' })
      const payload = { type: 'browser_command_result', command_id: message.command_id, job_id: message.job_id, session_id: message.session_id, status: 'completed', elapsed_ms: Math.round(performance.now() - started), result: result || {}, acknowledged: false }
      await this.storeResult(payload); this.bridge.send(payload)
      await this.sessions.emit('command_completed', session, { command_id: message.command_id, elapsed_ms: payload.elapsed_ms })
      return payload
    } catch (error) { return await this.sendError(message, error, started) }
    finally { clearTimeout(timer); this.running.delete(message.command_id); if (session) await this.sessions.setExecution(session, { runningCommand: null, cancellationRequested: false }) }
  }

  async handleSequence(raw) {
    const ident = String(raw?.command_id || '')
    if (!ident || raw?.protocol_version !== '2.0' || !Array.isArray(raw.commands) || !raw.commands.length || raw.commands.length > 100) {
      return this.sendError(raw, Object.assign(new Error('Invalid browser command sequence'), { code: 'invalid_command' }))
    }
    const prior = (await this.results()).find(row => row.command_id === ident)
    if (prior) { this.bridge.send(prior); return }
    const controller = new AbortController(); this.running.set(ident, controller)
    this.bridge.send({ type: 'browser_command_sequence_ack', command_id: ident, session_id: raw.session_id })
    const started = performance.now(); const results = []
    try {
      const config = await this.bridge.config()
      const session = await this.sessions.ensure(raw.session_id, config.connectionId, raw.allowed_hosts)
      for (let index = 0; index < raw.commands.length; index += 1) {
        while (session.state === 'paused') { if (controller.signal.aborted) throw Object.assign(new Error('Cancelled'), { code: 'cancelled' }); await new Promise(resolve => setTimeout(resolve, 100)) }
        const row = raw.commands[index]
        const message = validateCommand({
          type: 'browser_command', protocol_version: raw.protocol_version,
          command_id: `${ident}:${String(row.command_id || index + 1)}`,
          job_id: raw.job_id, session_id: raw.session_id, command: row.command,
          parameters: row.parameters || {}, allowed_hosts: raw.allowed_hosts,
          timeout_ms: Number(row.timeout_ms || raw.timeout_ms),
        })
        const result = await this.execute(message, controller.signal, session, config.connectionId)
        results.push({ command_id: row.command_id || `step_${index + 1}`, status: 'completed', result })
        this.bridge.send({ type: 'browser_command_sequence_progress', command_id: ident, progress: Math.round(((index + 1) / raw.commands.length) * 99), message: `Completed ${index + 1}/${raw.commands.length}` })
      }
      const payload = { type: 'browser_command_sequence_result', command_id: ident, job_id: raw.job_id, session_id: raw.session_id, status: 'completed', elapsed_ms: Math.round(performance.now() - started), result: { results, active_tab_id: session.activeTabId }, acknowledged: false }
      await this.storeResult(payload); this.bridge.send(payload)
    } catch (error) { await this.sendError(raw, error, started) }
    finally { this.running.delete(ident) }
  }

  async sendError(message, error, started = performance.now()) {
    const code = error?.code || 'execution_failed'
    const status = ['cancelled', 'unsupported_operation', 'awaiting_user_action'].includes(code) ? code : 'failed'
    const payload = { type: 'browser_command_error', command_id: String(message?.command_id || ''), job_id: message?.job_id, session_id: message?.session_id, status, elapsed_ms: Math.round(performance.now() - started), result: {}, error: { code, message: String(error?.message || error).slice(0, 2000) }, acknowledged: false }
    if (payload.command_id) await this.storeResult(payload)
    const session = this.sessions.sessions.get(String(message?.session_id || ''))
    if (session) {
      await this.sessions.emit(code === 'cancelled' ? 'command_cancelled' : 'command_failed', session, { command_id: payload.command_id, error_code: code })
      if (code === 'awaiting_user_action') await this.sessions.emit(/verification/i.test(payload.error.message) ? 'captcha_detected' : 'user_action_required', session, { command_id: payload.command_id })
      if (code === 'login_required') await this.sessions.emit('login_required', session, { command_id: payload.command_id })
    }
    this.bridge.send(payload); return payload
  }

  async execute(message, signal, session, connectionId) {
    if (signal.aborted) throw Object.assign(new Error('Cancelled'), { code: 'cancelled' })
    while (session.state === 'paused' && !['session_status', 'session_get', 'session_close'].includes(message.command)) { if (signal.aborted) throw Object.assign(new Error('Cancelled'), { code: 'cancelled' }); await new Promise(resolve => setTimeout(resolve, 100)) }
    const context = { tabs: this.tabs, sessions: this.sessions, session, connectionId, tabId: session.activeTabId, allowedHosts: message.allowed_hosts, signal, timeoutMs: message.timeout_ms }
    if (message.command === 'macro_run') return runCML(message.parameters.source, message.parameters.inputs, context, async step => {
      if (signal.aborted) throw Object.assign(new Error('Cancelled'), {code:'cancelled'})
      // Use the same validated executor and session. Never enqueue inside its own queue.
      return this.execute(step, signal, session, connectionId)
    }, async progress => {
      await this.sessions.emit('macro_progress', session, {command_id:message.command_id,...progress})
    })
    if (STORAGE_COMMANDS.has(message.command)) return this.storage.execute(message.command, message.parameters, context)
    if (VARIABLE_COMMANDS.has(message.command)) return this.variables.execute(message.command, message.parameters, context)
    if (RECORDER_COMMANDS.has(message.command)) return executeRecorder(message.command, message.parameters, context, this.bridge.recorder)
    if (LOGIC_COMMANDS.has(message.command)) return executeLogic(message.command, message.parameters, context)
    if (DIAGNOSTIC_COMMANDS.has(message.command)) return executeDiagnostics(message.command, message.parameters, context, this, capabilities)
    if (WAIT_COMMANDS.has(message.command)) return executeWait(message.command, message.parameters, context, (command, parameters) => this.execute({...message,command,parameters},signal,session,connectionId))
    if (message.command.startsWith('session_')) { const result = await this.sessions.command(message.command, message.parameters, context); if (['session_close','session_forget'].includes(message.command)) this.variables.clear(session); return result }
    if (message.command.startsWith('cookies_')) return this.cookies.command(message.command, message.parameters, context)
    if (BROWSER_COMMANDS.has(message.command)) return executeBrowser(message.command, message.parameters, context)
    if (MEDIA_COMMANDS.has(message.command)) return executeMedia(message.command, message.parameters, context)
    if (ACCOUNT_COMMANDS.has(message.command)) return executeAccount(message.command, message.parameters, context)
    if (MOUSE_COMMANDS.has(message.command)) {
      return executeMouse(message.command, message.parameters, context, async (command, parameters) => {
        if (signal.aborted) throw Object.assign(new Error('Cancelled'), { code: 'cancelled' })
        const tabId = this.sessions.assertTab(session)
        return this.tabs.run(tabId, executeInPage, [command, parameters], session.activeFrameId || 0)
      })
    }
    if (message.command === 'screenshot') return captureScreenshot(message, context)
    if (message.command === 'wait_for_navigation') return waitForNavigation(message, context)
    if (message.command === 'wait' && !message.parameters.target) { const duration = Math.min(Number(message.parameters.milliseconds || 0), message.timeout_ms); const end = Date.now()+duration; while(Date.now()<end) { if(signal.aborted) throw Object.assign(new Error('Cancelled'),{code:'cancelled'}); await new Promise(r=>setTimeout(r,Math.min(100,Math.max(0,end-Date.now())))) } return {waited_ms:duration} }
    if (ELEMENT_COMMANDS.has(message.command) || KEYBOARD_COMMANDS.has(message.command) || PAGE_COMMANDS.has(message.command)) {
      const tabId = this.sessions.assertTab(session); const tab = await chrome.tabs.get(tabId); this.tabs.assertAllowed(tab.url, message.allowed_hosts)
      if (FRAME_COMMANDS.has(message.command)) return executeFrame(message.command,message.parameters,context)
      await assertFrame(context,tabId)
      if (['wait', 'wait_for_element'].includes(message.command)) {
        const deadline = Date.now() + Number(message.parameters.timeout_ms || message.timeout_ms); const desired = message.parameters.state || 'visible'
        while (Date.now() < deadline) {
          if(signal.aborted) throw Object.assign(new Error('Cancelled'), {code:'cancelled'})
          try { const result = await this.tabs.run(tab.id, executeInPage, ['is_visible', { target: message.parameters.target }], session.activeFrameId); const ok = desired === 'hidden' ? !result.visible : result.visible; if (ok) return { state: desired, found: desired !== 'hidden' } } catch (error) { if (desired === 'hidden' || desired === 'detached') return { state: desired, found: false } }
          await new Promise(r => setTimeout(r, 150))
        }
        throw Object.assign(new Error('Element wait timed out'), { code: 'timeout' })
      }
      const result = await this.tabs.run(tab.id, executeInPage, [message.command, message.parameters], session.activeFrameId); return { tab_id: tab.id, frame_id: session.activeFrameId, ...result }
    }
    throw Object.assign(new Error(`Unsupported operation: ${message.command}`), { code: 'unsupported_operation' })
  }
}

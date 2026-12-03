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

async function executeInPage(command, parameters) {
  const challenge = () => Boolean(document.querySelector('iframe[src*="recaptcha"],iframe[src*="hcaptcha"],iframe[src*="challenges.cloudflare.com"],.g-recaptcha,.h-captcha,.cf-turnstile'))
  const visible = element => {
    if (!element) return false
    const rect = element.getBoundingClientRect(); const style = getComputedStyle(element)
    return rect.width > 0 && rect.height > 0 && style.display !== 'none' && style.visibility !== 'hidden' && Number(style.opacity || 1) > 0
  }
  const resolve = target => {
    if (typeof target === 'string') return document.querySelector(target)
    if (!target || typeof target !== 'object') return null
    const strategy = String(target.strategy || 'css'); const value = String(target.value || '')
    if (strategy === 'css') return document.querySelector(value)
    if (strategy === 'xpath') return document.evaluate(value, document, null, XPathResult.FIRST_ORDERED_NODE_TYPE, null).singleNodeValue
    if (strategy === 'reference') return document.querySelector(`[data-cliptora-agent="${CSS.escape(value)}"]`)
    const candidates = [...document.querySelectorAll('button,a,input,textarea,select,label,[role],[contenteditable="true"]')]
    if (strategy === 'text') return candidates.find(el => String(el.innerText || el.textContent || '').trim() === value) || null
    if (strategy === 'label') return candidates.find(el => String(el.getAttribute('aria-label') || '').trim() === value) || [...document.querySelectorAll('label')].find(el => el.innerText.trim() === value)?.control || null
    if (strategy === 'placeholder') return document.querySelector(`[placeholder="${CSS.escape(value)}"]`)
    if (strategy === 'role') return candidates.find(el => el.getAttribute('role') === String(target.role || value) && (!target.name || String(el.getAttribute('aria-label') || el.innerText || '').trim() === String(target.name))) || null
    return null
  }
  const protectedElement = element => Boolean(element?.matches?.('input[type="password"],input[type="hidden"],[autocomplete="one-time-code"],[autocomplete="current-password"],[autocomplete="new-password"]'))
  const describe = (element, index) => ({
    element_id: String(index + 1), tag: element.tagName.toLowerCase(), role: element.getAttribute('role') || '',
    type: element.getAttribute('type') || '', label: String(element.getAttribute('aria-label') || element.getAttribute('placeholder') || element.innerText || element.textContent || '').trim().slice(0, 180),
    enabled: !element.disabled, visible: visible(element),
  })
  const event = (name, options = {}) => new MouseEvent(name, { bubbles: true, cancelable: true, view: window, ...options })
  const fill = (element, value) => {
    if (protectedElement(element)) throw Object.assign(new Error('Protected authentication element'), { code: 'protected_element' })
    if (element instanceof HTMLInputElement || element instanceof HTMLTextAreaElement) {
      if (element.type === 'file') throw Object.assign(new Error('File inputs require user action'), { code: 'awaiting_user_action' })
      const proto = element instanceof HTMLTextAreaElement ? HTMLTextAreaElement.prototype : HTMLInputElement.prototype
      const setter = Object.getOwnPropertyDescriptor(proto, 'value')?.set
      if (!setter) throw new Error('Element is not editable')
      setter.call(element, String(value)); element.dispatchEvent(new InputEvent('input', { bubbles: true, inputType: 'insertText', data: String(value) })); element.dispatchEvent(new Event('change', { bubbles: true })); return
    }
    if (element?.isContentEditable) { element.textContent = String(value); element.dispatchEvent(new InputEvent('input', { bubbles: true, inputType: 'insertText', data: String(value) })); return }
    throw new Error('Element is not editable')
  }
  if (['snapshot', 'get_visible_text'].includes(command)) {
    const maxText = Math.max(100, Math.min(Number(parameters.max_text_chars || parameters.max_chars || 6500), 20000))
    const result = { url: location.href.slice(0, 2000), title: document.title.slice(0, 500), text: String(document.body?.innerText || '').slice(0, maxText) }
    if (command === 'snapshot') {
      const max = Math.max(1, Math.min(Number(parameters.max_elements || 120), 200))
      const elements = [...document.querySelectorAll('button,a,input,textarea,select,[role="button"],[contenteditable="true"]')].filter(el => visible(el) && !protectedElement(el)).slice(0, max)
      elements.forEach((el, i) => el.setAttribute('data-cliptora-agent', String(i + 1)))
      result.elements = elements.map(describe)
    }
    return result
  }
  if (command === 'get_page_dimensions') return { viewport_width: innerWidth, viewport_height: innerHeight, document_width: document.documentElement.scrollWidth, document_height: document.documentElement.scrollHeight }
  if (command === 'get_scroll_position') return { x: scrollX, y: scrollY }
  if (command === 'extract_links') return { links: [...document.querySelectorAll('a[href]')].slice(0, Math.min(Number(parameters.limit || 200), 500)).map(a => ({ text: String(a.innerText || a.textContent || '').trim().slice(0, 500), url: a.href.slice(0, 4000) })) }
  if (command === 'extract_images') return { images: [...document.images].slice(0, Math.min(Number(parameters.limit || 200), 500)).map(img => ({ src: img.currentSrc || img.src, alt: String(img.alt || '').slice(0, 500), width: img.naturalWidth, height: img.naturalHeight })) }
  if (command === 'storage_metadata') {
    const kind = String(parameters.kind || 'all'); const result = {}
    if (kind === 'all' || kind === 'local_storage') result.local_storage = { keys: Object.keys(localStorage).filter(key => !/token|secret|auth|session|password/i.test(key)).slice(0, 200), count: localStorage.length }
    if (kind === 'all' || kind === 'session_storage') result.session_storage = { keys: Object.keys(sessionStorage).filter(key => !/token|secret|auth|session|password/i.test(key)).slice(0, 200), count: sessionStorage.length }
    if ((kind === 'all' || kind === 'indexeddb') && indexedDB.databases) result.indexeddb = { databases: (await indexedDB.databases()).map(db => ({ name: /token|secret|auth|session|password/i.test(db.name || '') ? '[protected]' : db.name, version: db.version })).slice(0, 100) }
    if (kind === 'all' || kind === 'cache') result.cache = { names: (await caches.keys()).filter(name => !/token|secret|auth|session|password/i.test(name)).slice(0, 100) }
    return result
  }
  if (command === 'storage_clear') {
    const kind = String(parameters.kind)
    if (kind === 'local_storage') localStorage.clear()
    else if (kind === 'session_storage') sessionStorage.clear()
    else if (kind === 'cache') for (const name of await caches.keys()) await caches.delete(name)
    else if (kind === 'indexeddb') for (const db of await indexedDB.databases()) if (db.name) indexedDB.deleteDatabase(db.name)
    else throw Object.assign(new Error('Unsupported storage kind'), { code: 'invalid_command' })
    return { kind, cleared: true }
  }
  if (['mouse_click', 'mouse_down', 'mouse_up', 'mouse_drag'].includes(command) && challenge()) throw Object.assign(new Error('Human verification required'), { code: 'awaiting_user_action' })
  if (command === 'scroll' && !parameters.target) { window.scrollBy(Number(parameters.delta_x || 0), Number(parameters.delta_y ?? parameters.pixels ?? (parameters.delta_x !== undefined ? 0 : 600))); return { scrolled: true, x: scrollX, y: scrollY } }
  if (command === 'mouse_move' && !parameters.target && Number.isFinite(parameters.x) && Number.isFinite(parameters.y)) {
    const el = document.elementFromPoint(parameters.x, parameters.y); if (el) el.dispatchEvent(event('mousemove', { clientX: parameters.x, clientY: parameters.y })); return { moved: Boolean(el) }
  }
  if (command === 'mouse_click' && !parameters.target && Number.isFinite(parameters.x) && Number.isFinite(parameters.y)) {
    const el = document.elementFromPoint(parameters.x, parameters.y); if (!el) throw new Error('No element at coordinates'); if (protectedElement(el)) throw Object.assign(new Error('Protected authentication element'), { code: 'protected_element' }); el.dispatchEvent(event('mousedown')); el.dispatchEvent(event('mouseup')); el.click(); return { clicked: true }
  }
  if (['mouse_down', 'mouse_up'].includes(command) && !parameters.target && Number.isFinite(parameters.x) && Number.isFinite(parameters.y)) {
    const el = document.elementFromPoint(parameters.x, parameters.y); if (!el) throw new Error('No element at coordinates')
    if (protectedElement(el)) throw Object.assign(new Error('Protected authentication element'), { code: 'protected_element' })
    el.dispatchEvent(event(command === 'mouse_down' ? 'mousedown' : 'mouseup', { clientX: parameters.x, clientY: parameters.y, button: parameters.button === 'right' ? 2 : 0 })); return { synthetic: true }
  }
  const element = ['press', 'key_down', 'key_up', 'keyboard_shortcut'].includes(command) && !parameters.target ? (document.activeElement || document.body) : resolve(parameters.target)
  if (command === 'exists') return { exists: Boolean(element) }
  if (command === 'count_elements') {
    if (typeof parameters.target !== 'string') return { count: element ? 1 : 0 }
    return { count: Math.min(document.querySelectorAll(parameters.target).length, 10000) }
  }
  if (command === 'find_elements') {
    const items = typeof parameters.target === 'string' ? [...document.querySelectorAll(parameters.target)] : (element ? [element] : [])
    return { elements: items.slice(0, Math.max(1, Math.min(Number(parameters.limit || 100), 200))).map(describe) }
  }
  if (!element) throw Object.assign(new Error('Element not found'), { code: 'element_not_found' })
  if (command === 'find_element') return { element: describe(element, 0) }
  if (['click', 'double_click', 'fill', 'type', 'clear', 'select', 'check', 'uncheck', 'press', 'mouse_click', 'mouse_drag'].includes(command) && challenge()) throw Object.assign(new Error('Human verification required'), { code: 'awaiting_user_action' })
  if (protectedElement(element)) throw Object.assign(new Error('Protected authentication element'), { code: 'protected_element' })
  if (command === 'is_visible') return { visible: visible(element) }
  if (command === 'is_enabled') return { enabled: !element.disabled && element.getAttribute('aria-disabled') !== 'true' }
  if (command === 'is_checked') return { checked: Boolean(element.checked || element.getAttribute('aria-checked') === 'true') }
  if (command === 'get_text' || command === 'extract_text') return { text: String(element.innerText || element.textContent || '').slice(0, 20000) }
  if (command === 'get_element_rect') { const rect = element.getBoundingClientRect(); return { x: rect.x, y: rect.y, width: rect.width, height: rect.height, top: rect.top, right: rect.right, bottom: rect.bottom, left: rect.left } }
  if (command === 'get_element_html') return { html: String(element.outerHTML || '').slice(0, Math.min(Number(parameters.max_chars || 50000), 100000)) }
  if (command === 'extract_table') {
    const rows = [...element.querySelectorAll('tr')].slice(0, Math.min(Number(parameters.limit || 500), 1000)).map(row => [...row.querySelectorAll('th,td')].map(cell => String(cell.innerText || cell.textContent || '').trim().slice(0, 5000)))
    return { rows, row_count: rows.length }
  }
  if (command === 'get_attribute') {
    const allowed = new Set(['id','class','role','title','alt','aria-label','aria-checked','aria-selected','placeholder','href','src','value','name','type'])
    const name = String(parameters.attribute || '').toLowerCase(); if (!allowed.has(name)) throw Object.assign(new Error('Attribute is not allowlisted'), { code: 'unsupported_operation' })
    return { value: element.getAttribute(name) }
  }
  if (command === 'scroll_into_view') { element.scrollIntoView({ block: 'center', inline: 'nearest' }); return { scrolled: true } }
  if (command === 'hover' || command === 'mouse_move') { element.dispatchEvent(event('mouseover')); element.dispatchEvent(event('mouseenter')); element.dispatchEvent(event('mousemove')); return { hovered: true } }
  if (command === 'click' || command === 'mouse_click') { element.click(); return { clicked: true } }
  if (command === 'double_click') { element.dispatchEvent(event('dblclick', { detail: 2 })); return { clicked: true, count: 2 } }
  if (command === 'right_click') { element.dispatchEvent(event('contextmenu', { button: 2 })); return { clicked: true, button: 'right', synthetic: true } }
  if (command === 'focus') { element.focus(); return { focused: document.activeElement === element } }
  if (command === 'blur') { element.blur(); return { blurred: document.activeElement !== element } }
  if (command === 'submit') { const form = element instanceof HTMLFormElement ? element : element.form || element.closest('form'); if (!form) throw new Error('Element is not associated with a form'); form.requestSubmit?.(); return { submitted: true } }
  if (command === 'fill') { fill(element, parameters.value); return { filled: true } }
  if (command === 'clear') { fill(element, ''); return { cleared: true } }
  if (command === 'type') {
    const current = element.value ?? element.textContent ?? ''; const value = String(parameters.value ?? '')
    if (parameters.delay_ms) { for (const char of value) { fill(element, String(element.value ?? element.textContent ?? '') + char); await new Promise(r => setTimeout(r, Math.min(Number(parameters.delay_ms), 250))) } }
    else fill(element, String(current) + value)
    return { typed: value.length }
  }
  if (command === 'select') { if (!(element instanceof HTMLSelectElement)) throw new Error('Select element required'); element.value = String(parameters.value); element.dispatchEvent(new Event('change', { bubbles: true })); return { selected: element.value } }
  if (command === 'check' || command === 'uncheck') { if (!(element instanceof HTMLInputElement) || !['checkbox','radio'].includes(element.type)) throw new Error('Checkable input required'); const desired = command === 'check'; if (element.checked !== desired) element.click(); return { checked: element.checked } }
  if (['press', 'key_down', 'key_up', 'keyboard_shortcut'].includes(command)) {
    const allowed = new Set(['Enter','Tab','Escape','ArrowDown','ArrowUp','ArrowLeft','ArrowRight','Backspace','Delete','Space','Home','End','PageUp','PageDown'])
    const modifier = new Set(['Control','Alt','Shift','Meta'])
    const keys = command === 'keyboard_shortcut' ? parameters.keys.map(String) : [String(parameters.key)]
    if (keys.some(key => !allowed.has(key) && !modifier.has(key) && !/^[A-Za-z0-9]$/.test(key))) throw Object.assign(new Error('Keyboard key is not allowlisted'), { code: 'unsupported_operation' })
    element.focus(); const options = { bubbles: true, ctrlKey: keys.includes('Control'), altKey: keys.includes('Alt'), shiftKey: keys.includes('Shift'), metaKey: keys.includes('Meta') }
    for (const key of keys) if (command !== 'key_up') element.dispatchEvent(new KeyboardEvent('keydown', { key, ...options }))
    for (const key of [...keys].reverse()) if (command !== 'key_down') element.dispatchEvent(new KeyboardEvent('keyup', { key, ...options }))
    if (keys.includes('Enter') && element.form) element.form.requestSubmit?.()
    return { keys, synthetic: true }
  }
  if (command === 'scroll') { element.scrollBy(Number(parameters.delta_x || 0), Number(parameters.delta_y ?? parameters.pixels ?? (parameters.delta_x !== undefined ? 0 : 600))); return { scrolled: true } }
  if (command === 'mouse_drag' || command === 'drag_and_drop') {
    const destination = resolve(parameters.destination) || document.elementFromPoint(parameters.end_x, parameters.end_y)
    if (!destination) throw new Error('Drag destination not found')
    if (protectedElement(destination)) throw Object.assign(new Error('Protected authentication element'), { code: 'protected_element' })
    element.dispatchEvent(event('mousedown')); destination.dispatchEvent(event('mousemove')); destination.dispatchEvent(event('mouseup')); return { dragged: true }
  }
  if (command === 'mouse_down' || command === 'mouse_up') { element.dispatchEvent(event(command === 'mouse_down' ? 'mousedown' : 'mouseup', { button: parameters.button === 'right' ? 2 : 0 })); return { synthetic: true } }
  throw Object.assign(new Error(`Unsupported page operation: ${command}`), { code: 'unsupported_operation' })
}

export class CommandExecutor {
  constructor(events, bridge) {
    this.events = events; this.bridge = bridge; this.tabs = new TabManager(); this.running = new Map()
    this.sessions = new SessionManager(events, bridge); this.cookies = new CookieManager(); this.sessionQueues = new Map(); this.maxPendingPerSession = 100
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
    if (LOGIC_COMMANDS.has(message.command)) return executeLogic(message.command, message.parameters, context)
    if (DIAGNOSTIC_COMMANDS.has(message.command)) return executeDiagnostics(message.command, message.parameters, context, this, capabilities)
    if (WAIT_COMMANDS.has(message.command)) return executeWait(message.command, message.parameters, context, (command, parameters) => this.execute({...message,command,parameters},signal,session,connectionId))
    if (message.command.startsWith('session_')) return this.sessions.command(message.command, message.parameters, context)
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
    if (message.command === 'screenshot') {
      if (message.parameters.full_page) throw Object.assign(new Error('Full-page capture is not available without DevTools access'), { code: 'unsupported_operation' })
      const tabId = this.sessions.assertTab(session); const tab = await chrome.tabs.get(tabId); this.tabs.assertAllowed(tab.url, message.allowed_hosts)
      const sensitive = await chrome.scripting.executeScript({ target: { tabId, allFrames: true }, world: 'ISOLATED', func: () => [...document.querySelectorAll('input[type="password"],[autocomplete="one-time-code"],[autocomplete="current-password"],[data-sensitive]')].some(element => { const rect = element.getBoundingClientRect(); const style = getComputedStyle(element); return rect.width > 0 && rect.height > 0 && style.visibility !== 'hidden' && style.display !== 'none' }) })
      if (sensitive.some(row => row.result === true)) throw Object.assign(new Error('Screenshot blocked because a sensitive field is visible'), { code: 'protected_element' })
      await chrome.tabs.update(tab.id, { active: true }); const dataUrl = await chrome.tabs.captureVisibleTab(tab.windowId, { format: message.parameters.format === 'jpeg' ? 'jpeg' : 'png', quality: message.parameters.quality })
      if (dataUrl.length > 6_000_000) throw new Error('Screenshot exceeds the result size limit')
      return { tab_id: tab.id, data_url: dataUrl }
    }
    if (message.command === 'wait_for_navigation') {
      const deadline = Date.now() + Number(message.parameters.timeout_ms || message.timeout_ms)
      const tabId = this.sessions.assertTab(session)
      while (Date.now() < deadline) { if (signal.aborted) throw Object.assign(new Error('Cancelled'), {code:'cancelled'}); const tab = await chrome.tabs.get(tabId); this.tabs.assertAllowed(tab.url, message.allowed_hosts); if (tab.status === 'complete' && (!message.parameters.url_contains || String(tab.url).includes(message.parameters.url_contains))) return { tab_id: tab.id, url: tab.url || '' }; await new Promise(r => setTimeout(r, 150)) }
      throw Object.assign(new Error('Navigation wait timed out'), { code: 'timeout' })
    }
    if (message.command === 'wait' && !message.parameters.target) { const duration = Math.min(Number(message.parameters.milliseconds || 0), message.timeout_ms); const end = Date.now()+duration; while(Date.now()<end) { if(signal.aborted) throw Object.assign(new Error('Cancelled'),{code:'cancelled'}); await new Promise(r=>setTimeout(r,Math.min(100,Math.max(0,end-Date.now())))) } return {waited_ms:duration} }
    if (ELEMENT_COMMANDS.has(message.command) || KEYBOARD_COMMANDS.has(message.command) || PAGE_COMMANDS.has(message.command)) {
      const tabId = this.sessions.assertTab(session); const tab = await chrome.tabs.get(tabId); this.tabs.assertAllowed(tab.url, message.allowed_hosts)
      if (message.command === 'list_frames') {
        const frames = await chrome.webNavigation.getAllFrames({ tabId })
        return { tab_id: tabId, frames: frames.map(frame => ({ frame_id: frame.frameId, parent_frame_id: frame.parentFrameId, url: frame.url.slice(0, 4000) })) }
      }
      if (message.command === 'switch_to_main_frame') { session.activeFrameId = 0; await this.sessions.persist(); return { tab_id: tabId, frame_id: 0 } }
      if (message.command === 'switch_frame') {
        if (!Number.isInteger(message.parameters.frame_id)) throw Object.assign(new Error('switch_frame requires a frame_id returned by list_frames'), { code: 'invalid_command' })
        const frames = await chrome.webNavigation.getAllFrames({ tabId })
        if (!frames.some(frame => frame.frameId === message.parameters.frame_id)) throw Object.assign(new Error('Frame was not found'), { code: 'not_found' })
        session.activeFrameId = message.parameters.frame_id; await this.sessions.persist(); return { tab_id: tabId, frame_id: session.activeFrameId }
      }
      const frames = await chrome.webNavigation.getAllFrames({tabId}); const frame = frames.find(f => f.frameId === (session.activeFrameId || 0)); if(!frame) throw new Error('Frame unavailable'); this.tabs.assertAllowed(frame.url,message.allowed_hosts);
      if (message.command === 'storage_clear') this.cookies.consume(message.parameters.confirmation_token, new URL(tab.url).hostname, `storage:${message.parameters.kind}`)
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
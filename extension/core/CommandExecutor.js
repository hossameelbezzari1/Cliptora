import { validateCommand } from './CommandRegistry.js'
import { TabManager } from './TabManager.js'
import { BROWSER_COMMANDS, executeBrowser } from '../commands/Browser.js'
import { ELEMENT_COMMANDS } from '../commands/Element.js'
import { KEYBOARD_COMMANDS } from '../commands/Keyboard.js'
import { MOUSE_COMMANDS } from '../commands/Mouse.js'
import { PAGE_COMMANDS } from '../commands/Page.js'
import { MEDIA_COMMANDS, executeMedia } from '../commands/Media.js'
import { ACCOUNT_COMMANDS, executeAccount } from '../commands/Account.js'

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
    const candidates = [...document.querySelectorAll('button,a,input,textarea,select,label,[role],[contenteditable="true"]')]
    if (strategy === 'text') return candidates.find(el => String(el.innerText || el.textContent || '').trim() === value) || null
    if (strategy === 'label') return candidates.find(el => String(el.getAttribute('aria-label') || '').trim() === value) || [...document.querySelectorAll('label')].find(el => el.innerText.trim() === value)?.control || null
    if (strategy === 'placeholder') return document.querySelector(`[placeholder="${CSS.escape(value)}"]`)
    if (strategy === 'role') return candidates.find(el => el.getAttribute('role') === String(target.role || value) && (!target.name || String(el.getAttribute('aria-label') || el.innerText || '').trim() === String(target.name))) || null
    return null
  }
  const protectedElement = element => Boolean(element?.matches?.('input[type="password"],input[type="hidden"]') || element?.closest?.('form')?.querySelector?.('input[type="password"]'))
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
  if (command === 'scroll' && !parameters.target) { window.scrollBy(Number(parameters.delta_x || 0), Number(parameters.delta_y ?? parameters.pixels ?? 600)); return { scrolled: true, x: scrollX, y: scrollY } }
  if (command === 'mouse_move' && !parameters.target && Number.isFinite(parameters.x) && Number.isFinite(parameters.y)) {
    const el = document.elementFromPoint(parameters.x, parameters.y); if (el) el.dispatchEvent(event('mousemove', { clientX: parameters.x, clientY: parameters.y })); return { moved: Boolean(el) }
  }
  if (command === 'mouse_click' && !parameters.target && Number.isFinite(parameters.x) && Number.isFinite(parameters.y)) {
    const el = document.elementFromPoint(parameters.x, parameters.y); if (!el) throw new Error('No element at coordinates'); el.dispatchEvent(event('mousedown')); el.dispatchEvent(event('mouseup')); el.click(); return { clicked: true }
  }
  const element = command === 'press' && !parameters.target ? (document.activeElement || document.body) : resolve(parameters.target)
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
  if (['click', 'double_click', 'fill', 'type', 'clear', 'select', 'check', 'uncheck', 'press', 'mouse_click', 'mouse_drag'].includes(command) && challenge()) throw Object.assign(new Error('Human verification required'), { code: 'awaiting_user_action' })
  if (protectedElement(element)) throw Object.assign(new Error('Protected authentication element'), { code: 'protected_element' })
  if (command === 'is_visible') return { visible: visible(element) }
  if (command === 'is_enabled') return { enabled: !element.disabled && element.getAttribute('aria-disabled') !== 'true' }
  if (command === 'extract_text') return { text: String(element.innerText || element.textContent || '').slice(0, 20000) }
  if (command === 'get_attribute') {
    const allowed = new Set(['id','class','role','title','alt','aria-label','aria-checked','aria-selected','placeholder','href','src','value','name','type'])
    const name = String(parameters.attribute || '').toLowerCase(); if (!allowed.has(name)) throw Object.assign(new Error('Attribute is not allowlisted'), { code: 'unsupported_operation' })
    return { value: element.getAttribute(name) }
  }
  if (command === 'scroll_into_view') { element.scrollIntoView({ block: 'center', inline: 'nearest' }); return { scrolled: true } }
  if (command === 'hover' || command === 'mouse_move') { element.dispatchEvent(event('mouseover')); element.dispatchEvent(event('mouseenter')); element.dispatchEvent(event('mousemove')); return { hovered: true } }
  if (command === 'click' || command === 'mouse_click') { element.click(); return { clicked: true } }
  if (command === 'double_click') { element.dispatchEvent(event('dblclick', { detail: 2 })); return { clicked: true, count: 2 } }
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
  if (command === 'press') {
    const allowed = new Set(['Enter','Tab','Escape','ArrowDown','ArrowUp','ArrowLeft','ArrowRight','Backspace','Delete','Space','Home','End','PageUp','PageDown'])
    const key = String(parameters.key); if (!allowed.has(key)) throw Object.assign(new Error('Keyboard key is not allowlisted'), { code: 'unsupported_operation' })
    element.focus(); element.dispatchEvent(new KeyboardEvent('keydown', { key, bubbles: true })); element.dispatchEvent(new KeyboardEvent('keyup', { key, bubbles: true })); if (key === 'Enter' && element.form) element.form.requestSubmit?.(); return { pressed: key }
  }
  if (command === 'scroll') { element.scrollBy(Number(parameters.delta_x || 0), Number(parameters.delta_y ?? parameters.pixels ?? 600)); return { scrolled: true } }
  if (command === 'mouse_drag') {
    const destination = resolve(parameters.destination) || document.elementFromPoint(parameters.end_x, parameters.end_y)
    if (!destination) throw new Error('Drag destination not found')
    element.dispatchEvent(event('mousedown')); destination.dispatchEvent(event('mousemove')); destination.dispatchEvent(event('mouseup')); return { dragged: true }
  }
  throw Object.assign(new Error(`Unsupported page operation: ${command}`), { code: 'unsupported_operation' })
}

export class CommandExecutor {
  constructor(events, bridge) { this.events = events; this.bridge = bridge; this.tabs = new TabManager(); this.running = new Map() }

  async results() { const data = await chrome.storage.local.get(['commandResults']); return Array.isArray(data.commandResults) ? data.commandResults : [] }
  async storeResult(result) { const items = await this.results(); const index = items.findIndex(row => row.command_id === result.command_id); if (index >= 0) items[index] = result; else items.push(result); await chrome.storage.local.set({ commandResults: items.slice(-500) }) }
  async acknowledge(commandId) { const items = await this.results(); const row = items.find(item => item.command_id === commandId); if (row) row.acknowledged = true; await chrome.storage.local.set({ commandResults: items.slice(-500) }) }
  async replay() { for (const row of await this.results()) if (!row.acknowledged) this.bridge.send(row) }
  cancel(commandId) { this.running.get(commandId)?.abort() }

  async handle(raw) {
    let message
    try { message = validateCommand(raw) } catch (error) { return this.sendError(raw, error) }
    const prior = (await this.results()).find(row => row.command_id === message.command_id)
    if (prior) { this.bridge.send(prior); return }
    if (this.running.has(message.command_id)) { this.bridge.send({ type: 'browser_command_ack', command_id: message.command_id, duplicate: true }); return }
    this.bridge.send({ type: 'browser_command_ack', command_id: message.command_id, job_id: message.job_id, session_id: message.session_id })
    this.bridge.send({ type: 'browser_command_progress', command_id: message.command_id, progress: 1, message: `Executing ${message.command}` })
    const controller = new AbortController(); this.running.set(message.command_id, controller)
    const started = performance.now()
    try {
      const result = await Promise.race([
        this.execute(message, controller.signal),
        new Promise((_, reject) => setTimeout(() => reject(Object.assign(new Error('Browser command timed out'), { code: 'timeout' })), message.timeout_ms)),
      ])
      if (controller.signal.aborted) throw Object.assign(new Error('Browser command cancelled'), { code: 'cancelled' })
      const payload = { type: 'browser_command_result', command_id: message.command_id, job_id: message.job_id, session_id: message.session_id, status: 'completed', elapsed_ms: Math.round(performance.now() - started), result: result || {}, acknowledged: false }
      await this.storeResult(payload); this.bridge.send(payload)
    } catch (error) { await this.sendError(message, error, started) }
    finally { this.running.delete(message.command_id) }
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
    const started = performance.now(); const results = []; let tabId = raw.tab_id
    try {
      for (let index = 0; index < raw.commands.length; index += 1) {
        const row = raw.commands[index]
        const message = validateCommand({
          type: 'browser_command', protocol_version: raw.protocol_version,
          command_id: `${ident}:${String(row.command_id || index + 1)}`,
          job_id: raw.job_id, session_id: raw.session_id, command: row.command,
          tab_id: Number.isInteger(row.tab_id) ? row.tab_id : tabId,
          parameters: row.parameters || {}, allowed_hosts: raw.allowed_hosts,
          timeout_ms: Number(row.timeout_ms || raw.timeout_ms),
        })
        const result = await this.execute(message, controller.signal)
        if (Number.isInteger(result?.tab_id)) tabId = result.tab_id
        results.push({ command_id: row.command_id || `step_${index + 1}`, status: 'completed', result })
        this.bridge.send({ type: 'browser_command_sequence_progress', command_id: ident, progress: Math.round(((index + 1) / raw.commands.length) * 99), message: `Completed ${index + 1}/${raw.commands.length}` })
      }
      const payload = { type: 'browser_command_sequence_result', command_id: ident, job_id: raw.job_id, session_id: raw.session_id, status: 'completed', elapsed_ms: Math.round(performance.now() - started), result: { results, tab_id: tabId }, acknowledged: false }
      await this.storeResult(payload); this.bridge.send(payload)
    } catch (error) { await this.sendError(raw, error, started) }
    finally { this.running.delete(ident) }
  }

  async sendError(message, error, started = performance.now()) {
    const code = error?.code || 'execution_failed'
    const status = ['cancelled', 'unsupported_operation', 'awaiting_user_action'].includes(code) ? code : 'failed'
    const payload = { type: 'browser_command_error', command_id: String(message?.command_id || ''), job_id: message?.job_id, session_id: message?.session_id, status, elapsed_ms: Math.round(performance.now() - started), result: {}, error: { code, message: String(error?.message || error).slice(0, 2000) }, acknowledged: false }
    if (payload.command_id) await this.storeResult(payload)
    this.bridge.send(payload); return payload
  }

  async execute(message, signal) {
    if (signal.aborted) throw Object.assign(new Error('Cancelled'), { code: 'cancelled' })
    const context = { tabs: this.tabs, tabId: message.tab_id, allowedHosts: message.allowed_hosts, signal }
    if (BROWSER_COMMANDS.has(message.command)) return executeBrowser(message.command, message.parameters, context)
    if (MEDIA_COMMANDS.has(message.command)) return executeMedia(message.command, message.parameters, context)
    if (ACCOUNT_COMMANDS.has(message.command)) return executeAccount(message.command, message.parameters, context)
    if (message.command === 'screenshot') {
      if (message.parameters.full_page) throw Object.assign(new Error('Full-page capture is not available without DevTools access'), { code: 'unsupported_operation' })
      const tab = await chrome.tabs.get(message.tab_id); this.tabs.assertAllowed(tab.url, message.allowed_hosts)
      await chrome.tabs.update(tab.id, { active: true }); const dataUrl = await chrome.tabs.captureVisibleTab(tab.windowId, { format: message.parameters.format === 'jpeg' ? 'jpeg' : 'png', quality: message.parameters.quality })
      if (dataUrl.length > 6_000_000) throw new Error('Screenshot exceeds the result size limit')
      return { tab_id: tab.id, data_url: dataUrl }
    }
    if (message.command === 'wait_for_navigation') {
      const deadline = Date.now() + Number(message.parameters.timeout_ms || message.timeout_ms)
      while (Date.now() < deadline) { const tab = await chrome.tabs.get(message.tab_id); this.tabs.assertAllowed(tab.url, message.allowed_hosts); if (tab.status === 'complete' && (!message.parameters.url_contains || String(tab.url).includes(message.parameters.url_contains))) return { tab_id: tab.id, url: tab.url || '' }; await new Promise(r => setTimeout(r, 150)) }
      throw Object.assign(new Error('Navigation wait timed out'), { code: 'timeout' })
    }
    if (message.command === 'wait' && !message.parameters.target) { await new Promise(r => setTimeout(r, Math.min(Number(message.parameters.milliseconds || 0), message.timeout_ms))); return { waited_ms: Number(message.parameters.milliseconds || 0) } }
    if (ELEMENT_COMMANDS.has(message.command) || KEYBOARD_COMMANDS.has(message.command) || MOUSE_COMMANDS.has(message.command) || PAGE_COMMANDS.has(message.command)) {
      const tab = await chrome.tabs.get(message.tab_id); this.tabs.assertAllowed(tab.url, message.allowed_hosts)
      if (['wait', 'wait_for_element'].includes(message.command)) {
        const deadline = Date.now() + Number(message.parameters.timeout_ms || message.timeout_ms); const desired = message.parameters.state || 'visible'
        while (Date.now() < deadline) {
          try { const result = await this.tabs.run(tab.id, executeInPage, ['is_visible', { target: message.parameters.target }]); const ok = desired === 'hidden' ? !result.visible : result.visible; if (ok) return { state: desired, found: desired !== 'hidden' } } catch (error) { if (desired === 'hidden' || desired === 'detached') return { state: desired, found: false } }
          await new Promise(r => setTimeout(r, 150))
        }
        throw Object.assign(new Error('Element wait timed out'), { code: 'timeout' })
      }
      const result = await this.tabs.run(tab.id, executeInPage, [message.command, message.parameters]); return { tab_id: tab.id, ...result }
    }
    throw Object.assign(new Error(`Unsupported operation: ${message.command}`), { code: 'unsupported_operation' })
  }
}

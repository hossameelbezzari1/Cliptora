const STORAGE_KEY = 'browserAgentRecordings'

function installRecorder(sessionId) {
  if (window.__cliptoraRecorderInstalled) { window.__cliptoraRecorderSession = sessionId; return }
  window.__cliptoraRecorderInstalled = true; window.__cliptoraRecorderSession = sessionId
  const sensitive = element => Boolean(element?.matches?.('input[type="password"],input[type="file"],[autocomplete="one-time-code"],[autocomplete="current-password"],[autocomplete="new-password"],[data-sensitive]') || /token|secret|password|passcode|otp|verification.?code/i.test(String(element?.name || element?.id || element?.getAttribute?.('aria-label') || '')))
  const selector = element => {
    if (!(element instanceof Element)) return null
    if (element.id && /^[A-Za-z][\w:.-]{0,100}$/.test(element.id)) return { strategy: 'css', value: `#${CSS.escape(element.id)}` }
    const label = element.getAttribute('aria-label'); if (label && label.length < 160) return { strategy: 'label', value: label }
    const placeholder = element.getAttribute('placeholder'); if (placeholder && placeholder.length < 160) return { strategy: 'placeholder', value: placeholder }
    const parts = []; let node = element
    while (node && node.nodeType === 1 && parts.length < 6) {
      let part = node.tagName.toLowerCase(); const parent = node.parentElement
      if (parent) { const siblings = [...parent.children].filter(item => item.tagName === node.tagName); if (siblings.length > 1) part += `:nth-of-type(${siblings.indexOf(node) + 1})` }
      parts.unshift(part); if (document.querySelectorAll(parts.join(' > ')).length === 1) break; node = parent
    }
    return { strategy: 'css', value: parts.join(' > ') }
  }
  const send = (command, parameters) => chrome.runtime.sendMessage({ type: 'cliptora_recorder_event', session_id: window.__cliptoraRecorderSession, command, parameters, url: location.href }).catch(() => {})
  document.addEventListener('click', event => { if (!sensitive(event.target)) { const target = selector(event.target); if (target) send('click', { target }) } }, true)
  document.addEventListener('change', event => {
    const element = event.target; if (sensitive(element)) return; const target = selector(element); if (!target) return
    if (element instanceof HTMLSelectElement) send('select', { target, value: element.value })
    else if (element instanceof HTMLInputElement && ['checkbox', 'radio'].includes(element.type)) send(element.checked ? 'check' : 'uncheck', { target })
    else if (element instanceof HTMLInputElement || element instanceof HTMLTextAreaElement) send('fill', { target, value: String(element.value || '').slice(0, 10000) })
  }, true)
  let scrollTimer = null
  addEventListener('scroll', () => { clearTimeout(scrollTimer); scrollTimer = setTimeout(() => send('scroll', { delta_x: scrollX, delta_y: scrollY }), 250) }, { passive: true })
  document.addEventListener('keydown', event => {
    if (sensitive(event.target) || (!event.ctrlKey && !event.altKey && !event.metaKey && event.key.length === 1)) return
    const keys = [event.ctrlKey && 'Control', event.altKey && 'Alt', event.shiftKey && 'Shift', event.metaKey && 'Meta', event.key].filter(Boolean)
    send(keys.length > 1 ? 'keyboard_shortcut' : 'press', keys.length > 1 ? { keys } : { key: event.key })
  }, true)
}

export class RecorderManager {
  constructor(events, bridge, sessions) { this.events = events; this.bridge = bridge; this.sessions = sessions; this.state = { status: 'stopped', session_id: null, commands: [], started_at: null } }
  async load() { const stored = await chrome.storage.local.get([STORAGE_KEY]); if (stored[STORAGE_KEY]) this.state = stored[STORAGE_KEY]; return this.state }
  async save() { this.state.commands = this.state.commands.slice(-1000); await chrome.storage.local.set({ [STORAGE_KEY]: this.state }) }
  async start(sessionId) {
    const config = await this.bridge.config(); const session = await this.sessions.ensure(sessionId, config.connectionId, ['invalid.local'], { create: false }).catch(async () => { await this.sessions.load(); return this.sessions.sessions.get(sessionId) })
    if (!session) throw new Error('Select an active browser session')
    this.state = { status: 'recording', session_id: sessionId, commands: [], started_at: new Date().toISOString() }; await this.save()
    for (const tabId of session.tabIds) await chrome.scripting.executeScript({ target: { tabId }, func: installRecorder, args: [sessionId], world: 'ISOLATED' }).catch(() => {})
    await this.events.emit('recorder_started', { session_id: sessionId }); return this.state
  }
  async pause() { await this.load(); this.state.status = 'paused'; await this.save(); return this.state }
  async resume() { await this.load(); this.state.status = 'recording'; await this.save(); return this.state }
  async stop() { await this.load(); this.state.status = 'stopped'; await this.save(); this.bridge.send({ type: 'browser_recording', protocol_version: '2.0', session_id: this.state.session_id, command_count: this.state.commands.length }); return this.state }
  async record(message, sender) {
    await this.load(); if (this.state.status !== 'recording' || message.session_id !== this.state.session_id) return
    const session = this.sessions.sessions.get(message.session_id); if (!session || !sender.tab?.id || !session.tabIds.has(sender.tab.id)) return
    this.state.commands.push({ command: message.command, parameters: message.parameters || {}, recorded_at: new Date().toISOString() }); await this.save()
  }
  async recordNavigation(sessionId, url) {
    await this.load(); if (this.state.status !== 'recording' || this.state.session_id !== sessionId) return
    const previous = this.state.commands.at(-1); if (previous?.command === 'navigate' && previous.parameters?.url === url) return
    this.state.commands.push({ command: 'navigate', parameters: { url: String(url).slice(0, 4000) }, recorded_at: new Date().toISOString() }); await this.save()
  }
  async recordTabChange(sessionId, index) {
    await this.load(); if (this.state.status !== 'recording' || this.state.session_id !== sessionId) return
    this.state.commands.push({ command: 'switch_tab', parameters: { index }, recorded_at: new Date().toISOString() }); await this.save()
  }
  async status() { await this.load(); return this.state }
  async import(commands) { if (!Array.isArray(commands) || commands.length > 1000) throw new Error('Invalid recording'); this.state = { status: 'stopped', session_id: null, commands, started_at: null }; await this.save(); return this.state }
}

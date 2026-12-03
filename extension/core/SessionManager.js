const STORAGE_KEY = 'browserAgentSessionsV2'
const MAX_SESSIONS = 20

function commandError(code, message) { return Object.assign(new Error(message), { code }) }

function normalizeHosts(hosts) {
  if (!Array.isArray(hosts) || !hosts.length || hosts.length > 30) throw commandError('invalid_command', 'A bounded authorized host list is required')
  return [...new Set(hosts.map(value => String(value).trim().toLowerCase().replace(/^\.+|\.+$/g, '')))]
}

function publicSession(session) {
  return {
    session_id: session.sessionId, connection_id: session.connectionId,
    tab_ids: [...session.tabIds], window_ids: [...session.windowIds],
    active_tab_id: session.activeTabId, active_window_id: session.activeWindowId,
    active_frame_id: session.activeFrameId, authorized_hosts: [...session.authorizedHosts],
    state: session.state, created_at: session.createdAt, last_activity: session.lastActivity,
    pending_commands: session.pendingCommands, running_command: session.runningCommand,
    cancellation_requested: session.cancellationRequested, isolated_profile: false,
  }
}

export class SessionManager {
  constructor(events, bridge) {
    this.events = events; this.bridge = bridge; this.sessions = new Map()
    this.selectedSessionId = null; this.loaded = false
  }

  async load() {
    if (this.loaded) return
    const stored = await chrome.storage.local.get([STORAGE_KEY, 'selectedBrowserAgentSession'])
    for (const row of Array.isArray(stored[STORAGE_KEY]) ? stored[STORAGE_KEY] : []) {
      if (!row?.session_id) continue
      this.sessions.set(row.session_id, {
        sessionId: row.session_id, connectionId: row.connection_id || '',
        tabIds: new Set((row.tab_ids || []).filter(Number.isInteger)), windowIds: new Set((row.window_ids || []).filter(Number.isInteger)),
        activeTabId: Number.isInteger(row.active_tab_id) ? row.active_tab_id : null,
        activeWindowId: Number.isInteger(row.active_window_id) ? row.active_window_id : null,
        activeFrameId: Number.isInteger(row.active_frame_id) ? row.active_frame_id : 0,
        authorizedHosts: normalizeHosts(row.authorized_hosts || ['invalid.local']), state: row.state === 'paused' ? 'paused' : 'ready',
        createdAt: row.created_at || new Date().toISOString(), lastActivity: row.last_activity || new Date().toISOString(),
        pendingCommands: 0, runningCommand: null, cancellationRequested: false,
      })
    }
    this.selectedSessionId = stored.selectedBrowserAgentSession || null; this.loaded = true
    await this.reconcileTabs()
  }

  async persist() {
    await chrome.storage.local.set({
      [STORAGE_KEY]: [...this.sessions.values()].map(publicSession),
      selectedBrowserAgentSession: this.selectedSessionId,
    })
  }

  async reconcileTabs() {
    for (const session of this.sessions.values()) {
      for (const tabId of [...session.tabIds]) {
        try { const tab = await chrome.tabs.get(tabId); if (Number.isInteger(tab.windowId)) session.windowIds.add(tab.windowId) }
        catch (_) { session.tabIds.delete(tabId); if (session.activeTabId === tabId) session.activeTabId = null }
      }
    }
    await this.persist()
  }

  async ensure(sessionId, connectionId, allowedHosts, { create = true } = {}) {
    await this.load()
    if (typeof sessionId !== 'string' || !/^[A-Za-z0-9._:-]{1,96}$/.test(sessionId)) throw commandError('invalid_session', 'A valid session_id is required')
    let session = this.sessions.get(sessionId)
    if (!session) {
      if (!create) throw commandError('session_not_found', 'Browser session was not found')
      if (this.sessions.size >= MAX_SESSIONS) throw commandError('queue_full', 'Browser session limit reached')
      session = { sessionId, connectionId: connectionId || '', tabIds: new Set(), windowIds: new Set(), activeTabId: null, activeWindowId: null, activeFrameId: 0, authorizedHosts: normalizeHosts(allowedHosts), state: 'ready', createdAt: new Date().toISOString(), lastActivity: new Date().toISOString(), pendingCommands: 0, runningCommand: null, cancellationRequested: false }
      this.sessions.set(sessionId, session); this.selectedSessionId = sessionId
      await this.persist(); await this.emit('session_created', session); return session
    }
    if (session.connectionId && connectionId && session.connectionId !== connectionId) throw commandError('session_not_owned', 'Browser session belongs to another connection')
    const hosts = normalizeHosts(allowedHosts)
    if (hosts.some(host => !session.authorizedHosts.includes(host))) throw commandError('host_not_allowed', 'Command host list exceeds the session authorization')
    session.lastActivity = new Date().toISOString(); return session
  }

  async addTab(session, tab) {
    if (!Number.isInteger(tab?.id)) throw commandError('invalid_tab', 'Browser did not return a tab')
    session.tabIds.add(tab.id); if (Number.isInteger(tab.windowId)) session.windowIds.add(tab.windowId)
    session.activeTabId = tab.id; session.activeWindowId = Number.isInteger(tab.windowId) ? tab.windowId : session.activeWindowId
    session.activeFrameId = 0; session.lastActivity = new Date().toISOString(); await this.persist()
  }

  async selectTab(session, tabId) {
    if (!Number.isInteger(tabId) || !session.tabIds.has(tabId)) throw commandError('tab_not_owned', 'Tab is not owned by this browser session')
    const tab = await chrome.tabs.get(tabId).catch(() => null)
    if (!tab) { session.tabIds.delete(tabId); await this.persist(); throw commandError('invalid_tab', 'Managed tab no longer exists') }
    session.activeTabId = tabId; session.activeWindowId = tab.windowId; session.activeFrameId = 0; await this.persist(); return tab
  }

  assertTab(session, tabId = session.activeTabId) {
    if (!Number.isInteger(tabId) || !session.tabIds.has(tabId)) throw commandError('tab_not_owned', 'Command requires a tab owned by this browser session')
    return tabId
  }

  async removeTab(tabId) {
    await this.load()
    for (const session of this.sessions.values()) {
      if (!session.tabIds.delete(tabId)) continue
      if (session.activeTabId === tabId) session.activeTabId = [...session.tabIds][0] || null
      await this.emit('tab_removed', session, { tab_id: tabId })
    }
    await this.persist()
  }

  async setExecution(session, patch) { Object.assign(session, patch, { lastActivity: new Date().toISOString() }); await this.persist() }
  async pause(sessionId) { await this.load(); const session = this.sessions.get(sessionId); if (!session) throw commandError('session_not_found', 'Browser session was not found'); session.state = 'paused'; await this.persist(); await this.emit('session_changed', session, { state: 'paused' }); return publicSession(session) }
  async resume(sessionId) { await this.load(); const session = this.sessions.get(sessionId); if (!session) throw commandError('session_not_found', 'Browser session was not found'); session.state = 'ready'; await this.persist(); await this.emit('session_changed', session, { state: 'ready' }); return publicSession(session) }

  async emit(event, session, detail = {}) {
    await this.events.emit(event, { session_id: session.sessionId, ...detail })
    this.bridge?.send({ type: 'browser_event', protocol_version: '2.0', event, session_id: session.sessionId, at: Date.now(), detail })
  }

  async command(command, parameters, context) {
    await this.load(); const session = context.session
    if (command === 'session_create' || command === 'session_get' || command === 'session_status') return publicSession(session)
    if (command === 'session_list') return { sessions: [...this.sessions.values()].map(publicSession), selected_session_id: this.selectedSessionId }
    if (command === 'session_select') {
      const selected = await this.ensure(parameters.session_id, context.connectionId, context.allowedHosts, { create: false })
      this.selectedSessionId = selected.sessionId; await this.persist(); await this.emit('session_changed', selected); return publicSession(selected)
    }
    if (command === 'session_close') {
      for (const tabId of [...session.tabIds]) await chrome.tabs.remove(tabId).catch(() => {})
      session.tabIds.clear(); session.windowIds.clear(); session.activeTabId = null; session.activeWindowId = null; session.state = 'closed'
      await this.persist(); await this.emit('session_closed', session); return publicSession(session)
    }
    if (command === 'session_forget') {
      if (session.tabIds.size) throw commandError('session_active', 'Close the session before forgetting it')
      this.sessions.delete(session.sessionId); if (this.selectedSessionId === session.sessionId) this.selectedSessionId = null
      await this.persist(); return { session_id: session.sessionId, forgotten: true }
    }
    throw commandError('unsupported_operation', `Unsupported session operation: ${command}`)
  }
}

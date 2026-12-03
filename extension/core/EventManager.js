export class EventManager {
  constructor() { this.last = new Map() }
  async emit(type, detail = {}) {
    const key = `${type}:${detail.session_id || ''}:${detail.command_id || ''}:${detail.tab_id || ''}`
    const current = Date.now(); const previous = this.last.get(key) || 0
    if (/progress|updated|scroll/.test(type) && current - previous < 250) return
    this.last.set(key, current)
    const entry = { type, detail, at: new Date().toISOString() }
    const stored = await chrome.storage.local.get(['recentLogs'])
    const logs = Array.isArray(stored.recentLogs) ? stored.recentLogs : []
    logs.push(entry)
    await chrome.storage.local.set({ recentLogs: logs.slice(-100), lastEvent: entry })
    try { await chrome.runtime.sendMessage({ type: 'bridge_event', event: entry }) } catch (_) {}
  }
}


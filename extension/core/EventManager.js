export class EventManager {
  async emit(type, detail = {}) {
    const entry = { type, detail, at: new Date().toISOString() }
    const stored = await chrome.storage.local.get(['recentLogs'])
    const logs = Array.isArray(stored.recentLogs) ? stored.recentLogs : []
    logs.push(entry)
    await chrome.storage.local.set({ recentLogs: logs.slice(-100), lastEvent: entry })
    try { await chrome.runtime.sendMessage({ type: 'bridge_event', event: entry }) } catch (_) {}
  }
}


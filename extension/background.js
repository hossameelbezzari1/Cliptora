import { Bridge } from './core/Bridge.js'
import { EventManager } from './core/EventManager.js'
import { JobQueue } from './core/JobQueue.js'

const events = new EventManager()
const queue = new JobQueue(events)
const bridge = new Bridge(events, queue)
function allowedPageOrigin(origin) {
  try {
    const url = new URL(origin)
    return url.protocol === 'http:' && ['localhost', '127.0.0.1'].includes(url.hostname)
  } catch (_) {
    return false
  }
}

queue.setBridge(bridge)

function handlePageMessage(message, origin, respond) {
  if (!allowedPageOrigin(origin)) {
    respond({ ok: false, error: 'Untrusted CLIPTORA page origin' })
    return false
  }
  if (message?.type === 'cliptora_bridge_detect') {
    bridge.installation().then(installationId => respond({
      ok: true, installed: true, extensionId: chrome.runtime.id,
      installationId, version: chrome.runtime.getManifest().version,
      nonce: message.nonce,
    })).catch(error => respond({ ok: false, error: String(error?.message || error) }))
    return true
  }
  if (message?.type === 'cliptora_bridge_authorize') {
    bridge.autoAuthorize(message, origin).then(respond).catch(error => {
      respond({ ok: false, error: String(error?.message || error) })
    })
    return true
  }
  respond({ ok: false, error: 'Unsupported external Browser Bridge message' })
  return false
}

chrome.runtime.onInstalled.addListener(() => bridge.start())
chrome.runtime.onStartup.addListener(() => bridge.start())
chrome.alarms.onAlarm.addListener(alarm => {
  if (alarm.name === 'cliptora-bridge-reconnect') bridge.start()
  if (alarm.name === 'cliptora-bridge-heartbeat') bridge.heartbeat()
})

chrome.runtime.onMessage.addListener((message, sender, respond) => {
  if (sender.tab && ['cliptora_bridge_detect', 'cliptora_bridge_authorize'].includes(message?.type)) {
    let origin = ''
    try { origin = new URL(sender.url || '').origin } catch (_) {}
    return handlePageMessage(message, origin, respond)
  }
  if (message?.type === 'cliptora_recorder_event') {
    bridge.recorder.record(message, sender).then(() => respond({ ok: true })).catch(error => respond({ ok: false, error: String(error?.message || error) }))
    return true
  }
  if (sender.tab || sender.id !== chrome.runtime.id || !String(sender.url || '').startsWith(chrome.runtime.getURL('popup/'))) { respond({ok:false,error:'Untrusted popup sender'}); return false }
  if (sender.tab || sender.id !== chrome.runtime.id || !String(sender.url || '').startsWith(chrome.runtime.getURL(''))) { respond({ok:false,error:'Untrusted popup sender'}); return false }
  bridge.handlePopupMessage(message).then(respond).catch(error => {
    respond({ ok: false, error: String(error?.message || error) })
  })
  return true
})

chrome.runtime.onMessageExternal.addListener((message, sender, respond) => {
  let origin = ''
  try { origin = new URL(sender.url || '').origin } catch (_) {}
  return handlePageMessage(message, origin, respond)
})

bridge.start()

chrome.tabs.onRemoved.addListener(tabId => { void bridge.commands.sessions.removeTab(tabId) })
chrome.tabs.onUpdated.addListener((tabId, changeInfo, tab) => {
  if (!changeInfo.url && changeInfo.status !== 'complete') return
  void (async () => {
    await bridge.commands.sessions.load()
    for (const session of bridge.commands.sessions.sessions.values()) {
      if (!session.tabIds.has(tabId)) continue
      await bridge.commands.sessions.emit('tab_updated', session, { tab_id: tabId, status: changeInfo.status || tab.status || '', url: changeInfo.url || tab.url || '' })
      if (changeInfo.url) await bridge.commands.sessions.emit('navigation_started', session, { tab_id: tabId, url: changeInfo.url })
      if (changeInfo.status === 'complete') { await bridge.commands.sessions.emit('navigation_completed', session, { tab_id: tabId, url: tab.url || '' }); await bridge.recorder.recordNavigation(session.sessionId, tab.url || '') }
    }
  })()
})
chrome.tabs.onActivated.addListener(activeInfo => {
  void (async () => { await bridge.commands.sessions.load(); for (const session of bridge.commands.sessions.sessions.values()) if (session.tabIds.has(activeInfo.tabId)) { await bridge.commands.sessions.selectTab(session, activeInfo.tabId); await bridge.recorder.recordTabChange(session.sessionId, [...session.tabIds].indexOf(activeInfo.tabId)) } })()
})
chrome.webNavigation.onErrorOccurred.addListener(details => {
  void (async () => { await bridge.commands.sessions.load(); for (const session of bridge.commands.sessions.sessions.values()) if (session.tabIds.has(details.tabId)) await bridge.commands.sessions.emit('navigation_failed', session, { tab_id: details.tabId, error: String(details.error || '').slice(0, 300) }) })()
})
chrome.downloads.onChanged.addListener(delta => {
  void (async () => {
    await bridge.commands.sessions.load()
    for (const session of bridge.commands.sessions.sessions.values()) {
      if (!session.downloadIds?.has(delta.id)) continue
      if (delta.state?.current === 'complete') await bridge.commands.sessions.emit('download_completed', session, { download_id: delta.id })
      else if (delta.error?.current) await bridge.commands.sessions.emit('download_failed', session, { download_id: delta.id, error: delta.error.current })
      else await bridge.commands.sessions.emit('download_progress', session, { download_id: delta.id })
    }
  })()
})

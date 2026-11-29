import { Bridge } from './core/Bridge.js'
import { EventManager } from './core/EventManager.js'
import { JobQueue } from './core/JobQueue.js'

const events = new EventManager()
const queue = new JobQueue(events)
const bridge = new Bridge(events, queue)
const ALLOWED_PAGE_ORIGINS = new Set(['http://localhost:5173', 'http://127.0.0.1:5173'])

queue.setBridge(bridge)

chrome.runtime.onInstalled.addListener(() => bridge.start())
chrome.runtime.onStartup.addListener(() => bridge.start())
chrome.alarms.onAlarm.addListener(alarm => {
  if (alarm.name === 'cliptora-bridge-reconnect') bridge.start()
  if (alarm.name === 'cliptora-bridge-heartbeat') bridge.heartbeat()
})

chrome.runtime.onMessage.addListener((message, _sender, respond) => {
  bridge.handlePopupMessage(message).then(respond).catch(error => {
    respond({ ok: false, error: String(error?.message || error) })
  })
  return true
})

chrome.runtime.onMessageExternal.addListener((message, sender, respond) => {
  let origin = ''
  try { origin = new URL(sender.url || '').origin } catch (_) {}
  if (!ALLOWED_PAGE_ORIGINS.has(origin)) {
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
})

bridge.start()


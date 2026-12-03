const REQUEST_CHANNEL = 'cliptora_browser_agent_request_v1'
const RESPONSE_CHANNEL = 'cliptora_browser_agent_response_v1'
const ALLOWED_TYPES = new Set(['cliptora_bridge_detect', 'cliptora_bridge_authorize'])

function allowedOrigin(origin) {
  try {
    const url = new URL(origin)
    return url.protocol === 'http:' && ['localhost', '127.0.0.1'].includes(url.hostname)
  } catch (_) {
    return false
  }
}

window.addEventListener('message', event => {
  if (event.source !== window || !allowedOrigin(event.origin)) return
  const envelope = event.data
  if (!envelope || envelope.channel !== REQUEST_CHANNEL) return
  const requestId = String(envelope.requestId || '')
  const message = envelope.message
  if (!/^[a-zA-Z0-9_-]{8,80}$/.test(requestId) || !message || !ALLOWED_TYPES.has(message.type)) return

  chrome.runtime.sendMessage(message, response => {
    const error = chrome.runtime.lastError?.message
    window.postMessage({
      channel: RESPONSE_CHANNEL,
      requestId,
      response: error ? { ok: false, error } : response,
    }, event.origin)
  })
})

window.postMessage({ channel: RESPONSE_CHANNEL, ready: true }, location.origin)

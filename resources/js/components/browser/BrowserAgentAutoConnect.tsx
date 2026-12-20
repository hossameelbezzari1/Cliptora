import { useEffect } from 'react'
import { useAuth } from '../../app/AuthProvider'
import { api } from '../../lib/api'

const EXTENSION_ID = 'ldimecocncnabobmngnkmmbihmiffkcd'
const BACKEND_URL = String(import.meta.env.VITE_BACKEND_URL || 'http://localhost:8100').replace(/\/$/, '')
const MESSAGE_TIMEOUT_MS = 5000
const RETRY_DELAYS_MS = [0, 1500, 3000, 7500, 15000, 30000]
const REQUEST_CHANNEL = 'cliptora_browser_agent_request_v1'
const RESPONSE_CHANNEL = 'cliptora_browser_agent_response_v1'

type ExternalRuntime = {
  sendMessage: (
    extensionId: string,
    message: Record<string, unknown>,
    callback: (response?: Record<string, unknown>) => void,
  ) => void
  lastError?: { message?: string }
}

function runtime(): ExternalRuntime | null {
  const value = (globalThis as typeof globalThis & {
    chrome?: { runtime?: ExternalRuntime }
  }).chrome?.runtime
  return value?.sendMessage ? value : null
}

function send(message: Record<string, unknown>): Promise<Record<string, unknown>> {
  return new Promise((resolve, reject) => {
    const bridge = runtime()
    let settled = false
    const requestId = crypto.randomUUID().replaceAll('-', '')
    const finish = (error?: Error, response?: Record<string, unknown>) => {
      if (settled) return
      settled = true
      window.clearTimeout(timer)
      window.removeEventListener('message', onPageResponse)
      if (error) reject(error)
      else resolve(response || {})
    }
    const accept = (response?: Record<string, unknown>) => {
      if (!response?.ok) { finish(new Error(String(response?.error || 'Browser Agent request failed'))); return }
      finish(undefined, response)
    }
    const onPageResponse = (event: MessageEvent) => {
      if (event.source !== window || event.origin !== location.origin) return
      if (event.data?.channel !== RESPONSE_CHANNEL || event.data?.requestId !== requestId) return
      accept(event.data.response)
    }
    const timer = window.setTimeout(() => {
      finish(new Error('Browser Agent did not respond in time'))
    }, MESSAGE_TIMEOUT_MS)
    window.addEventListener('message', onPageResponse)
    if (bridge) {
      bridge.sendMessage(EXTENSION_ID, message, response => {
        const error = runtime()?.lastError
        if (error) { finish(new Error(error.message || 'Browser Agent did not respond')); return }
        accept(response)
      })
      return
    }
    window.postMessage({ channel: REQUEST_CHANNEL, requestId, message }, location.origin)
  })
}

export function BrowserAgentAutoConnect() {
  const { user } = useAuth()

  useEffect(() => {
    if (!user) return
    let cancelled = false

    const authorize = async () => {
      try {
        const pageNonce = crypto.randomUUID().replaceAll('-', '')
        const detected = await send({ type: 'cliptora_bridge_detect', nonce: pageNonce })
        if (detected.installed !== true || detected.extensionId !== EXTENSION_ID || detected.nonce !== pageNonce) throw new Error('Browser Agent detection response was invalid')
        const installationId = String(detected.installationId || '')
        const ticket = await api<{ authorization_ticket: string }>('/browser-bridge/authorize', {
          method: 'POST',
          body: JSON.stringify({ installation_id: installationId, extension_id: EXTENSION_ID, page_nonce: pageNonce }),
        })
        await send({
          type: 'cliptora_bridge_authorize', ticket: ticket.authorization_ticket,
          installationId, extensionId: EXTENSION_ID, pageOrigin: location.origin,
          pageNonce, serverAddress: BACKEND_URL,
        })
        if (cancelled) return true
        window.dispatchEvent(new CustomEvent('cliptora-browser-agent', { detail: { status: 'connected' } }))
        return true
      } catch (error) {
        if (cancelled) return false
        window.dispatchEvent(new CustomEvent('cliptora-browser-agent', { detail: { status: 'unavailable', message: String(error) } }))
        return false
      }
    }

    void (async () => {
      for (const delay of RETRY_DELAYS_MS) {
        if (cancelled) return
        if (delay) await new Promise(resolve => window.setTimeout(resolve, delay))
        if (cancelled || await authorize()) return
      }
    })()

    return () => { cancelled = true }
  }, [user])

  return null
}

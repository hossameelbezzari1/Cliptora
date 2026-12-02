import { useEffect } from 'react'
import { useAuth } from '../../app/AuthProvider'
import { api } from '../../lib/api'

const EXTENSION_ID = 'ldimecocncnabobmngnkmmbihmiffkcd'
const SESSION_KEY = 'cliptora-browser-agent-authorized'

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
    if (!bridge) { reject(new Error('Browser Agent is not installed')); return }
    bridge.sendMessage(EXTENSION_ID, message, response => {
      const error = runtime()?.lastError
      if (error) { reject(new Error(error.message || 'Browser Agent did not respond')); return }
      if (!response?.ok) { reject(new Error(String(response?.error || 'Browser Agent request failed'))); return }
      resolve(response)
    })
  })
}

export function BrowserAgentAutoConnect() {
  const { user } = useAuth()

  useEffect(() => {
    if (!user || sessionStorage.getItem(SESSION_KEY) === 'running') return
    sessionStorage.setItem(SESSION_KEY, 'running')
    void (async () => {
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
          pageNonce,
        })
        sessionStorage.setItem(SESSION_KEY, 'complete')
        window.dispatchEvent(new CustomEvent('cliptora-browser-agent', { detail: { status: 'connected' } }))
      } catch (error) {
        sessionStorage.removeItem(SESSION_KEY)
        window.dispatchEvent(new CustomEvent('cliptora-browser-agent', { detail: { status: 'unavailable', message: String(error) } }))
      }
    })()
  }, [user])

  return null
}

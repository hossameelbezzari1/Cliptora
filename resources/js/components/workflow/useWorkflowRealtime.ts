import { useEffect, useRef, useState } from 'react'
import type { WorkflowRun } from './workflowTypes'

export type WorkflowRealtimeState =
  | 'disconnected'
  | 'connecting'
  | 'connected'
  | 'reconnecting'

type SnapshotMessage = {
  type: 'snapshot'
  project_id: number
  runs: WorkflowRun[]
}

type RunUpdateMessage = {
  type: 'run_update'
  project_id: number
  is_new?: boolean
  run: WorkflowRun
}

type RealtimeMessage =
  | SnapshotMessage
  | RunUpdateMessage
  | { type: 'heartbeat' | 'pong'; ts?: number }

type UseWorkflowRealtimeOptions = {
  projectId: number
  enabled: boolean
  onSnapshot: (runs: WorkflowRun[]) => void
  onRunUpdate: (run: WorkflowRun, isNew: boolean) => void
}

function buildWorkflowWsUrl(projectId: number): string {
  const protocol = window.location.protocol === 'https:' ? 'wss:' : 'ws:'
  return `${protocol}//${window.location.host}/api/v1/workflows/${projectId}/ws`
}

export function useWorkflowRealtime({
  projectId,
  enabled,
  onSnapshot,
  onRunUpdate,
}: UseWorkflowRealtimeOptions): WorkflowRealtimeState {
  const [state, setState] = useState<WorkflowRealtimeState>('disconnected')
  const onSnapshotRef = useRef(onSnapshot)
  const onRunUpdateRef = useRef(onRunUpdate)

  useEffect(() => {
    onSnapshotRef.current = onSnapshot
  }, [onSnapshot])

  useEffect(() => {
    onRunUpdateRef.current = onRunUpdate
  }, [onRunUpdate])

  useEffect(() => {
    if (!enabled || !projectId || typeof window === 'undefined' || typeof WebSocket === 'undefined') {
      setState('disconnected')
      return
    }

    let disposed = false
    let socket: WebSocket | null = null
    let reconnectTimer: number | null = null
    let pingTimer: number | null = null
    let attempt = 0

    const clearTimers = () => {
      if (reconnectTimer !== null) {
        window.clearTimeout(reconnectTimer)
        reconnectTimer = null
      }
      if (pingTimer !== null) {
        window.clearInterval(pingTimer)
        pingTimer = null
      }
    }

    const scheduleReconnect = () => {
      if (disposed) return
      clearTimers()
      const delay = Math.min(10000, 1000 * Math.pow(2, Math.min(attempt, 4)))
      attempt += 1
      setState('reconnecting')
      reconnectTimer = window.setTimeout(() => {
        connect()
      }, delay)
    }

    const connect = () => {
      if (disposed) return
      clearTimers()
      setState(attempt === 0 ? 'connecting' : 'reconnecting')

      try {
        socket = new WebSocket(buildWorkflowWsUrl(projectId))
      } catch {
        scheduleReconnect()
        return
      }

      socket.onopen = () => {
        if (disposed) {
          socket?.close()
          return
        }
        attempt = 0
        setState('connected')
        pingTimer = window.setInterval(() => {
          if (socket && socket.readyState === WebSocket.OPEN) {
            try {
              socket.send(JSON.stringify({ type: 'ping' }))
            } catch {
              // Ignore transient send failures; onclose handles reconnect.
            }
          }
        }, 25000)
      }

      socket.onmessage = (event: MessageEvent) => {
        if (disposed) return
        try {
          const payload = JSON.parse(String(event.data)) as RealtimeMessage
          if (!payload || typeof payload !== 'object') return
          if (payload.type === 'snapshot' && Array.isArray(payload.runs)) {
            onSnapshotRef.current(payload.runs)
          } else if (payload.type === 'run_update' && payload.run && typeof payload.run === 'object') {
            onRunUpdateRef.current(payload.run, Boolean(payload.is_new))
          }
        } catch {
          // Ignore malformed frames.
        }
      }

      socket.onerror = () => {
        // Browser always fires onclose after onerror.
      }

      socket.onclose = (event: CloseEvent) => {
        clearTimers()
        if (disposed) return
        // Do not loop forever on auth/permission rejections.
        if (event.code === 4401 || event.code === 4403) {
          setState('disconnected')
          return
        }
        scheduleReconnect()
      }
    }

    const handleOnline = () => {
      if (!disposed && (!socket || socket.readyState !== WebSocket.OPEN)) {
        attempt = 0
        connect()
      }
    }

    window.addEventListener('online', handleOnline)
    connect()

    return () => {
      disposed = true
      window.removeEventListener('online', handleOnline)
      clearTimers()
      if (socket) {
        socket.onopen = null
        socket.onmessage = null
        socket.onerror = null
        socket.onclose = null
        try {
          socket.close()
        } catch {
          // Ignore close errors during unmount.
        }
      }
      setState('disconnected')
    }
  }, [projectId, enabled])

  return state
}

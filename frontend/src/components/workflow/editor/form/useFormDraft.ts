import { useEffect, useRef, useState } from 'react'

import { api, csrfToken } from '../../../../lib/api'
import { restoreFormDraft, serializeFormDraft } from './formDraft'
import { formDefaults, type FormField, type FormValue } from './formTypes'

type Values = Record<string, FormValue>

// A dialog may reopen while its last save is still in flight.
const writes = new Map<string, Promise<void>>()

function writeDraft(path: string, body: string) {
  const save = () => api<void>(path, {
    method: 'PUT', body, keepalive: new Blob([body]).size < 60 * 1024,
  })
  const previous = writes.get(path)
  const request = previous ? previous.then(save, save) : save()
  writes.set(path, request)
  return request.finally(() => {
    if (writes.get(path) === request) writes.delete(path)
  })
}

export function useFormDraft(path: string | undefined, fields: FormField[]) {
  // Each dialog is keyed by the form it edits.
  const [initialFields] = useState(fields)
  const [values, setValues] = useState(() => formDefaults(initialFields))
  const [loading, setLoading] = useState(!!path)
  const [loadFailed, setLoadFailed] = useState(false)
  const [saveError, setSaveError] = useState('')
  const [attempt, setAttempt] = useState(0)
  const pending = useRef<string | null>(null)
  const timer = useRef<number | undefined>(undefined)
  const revision = useRef(0)

  function flush() {
    window.clearTimeout(timer.current)
    const body = pending.current
    if (!path || body === null) return
    pending.current = null
    const current = revision.current
    void writeDraft(path, body).catch(reason => {
      if (revision.current === current) {
        setSaveError(reason instanceof Error ? reason.message : 'Unable to save form.')
      }
    })
  }

  useEffect(() => {
    if (!path) return
    let active = true
    setLoading(true)
    setLoadFailed(false)
    async function load(url: string) {
      await writes.get(url)?.catch(() => undefined)
      if (!active) return
      // A first edit flushed on pagehide cannot wait for a second network request.
      const [draft] = await Promise.all([
        api<{values: Record<string, unknown>}>(url, { cache: 'no-store' }),
        csrfToken(),
      ])
      if (active) setValues(restoreFormDraft(initialFields, draft.values))
    }
    void load(path).catch(() => {
      if (active) setLoadFailed(true)
    }).finally(() => {
      if (active) setLoading(false)
    })

    const onHidden = () => { if (document.hidden) flush() }
    document.addEventListener('visibilitychange', onHidden)
    window.addEventListener('pagehide', flush)
    return () => {
      active = false
      document.removeEventListener('visibilitychange', onHidden)
      window.removeEventListener('pagehide', flush)
      flush()
    }
  }, [path, initialFields, attempt])

  function update(next: Values, immediate = false) {
    setValues(next)
    if (!path || loadFailed || loading) return
    setSaveError('')
    revision.current++
    pending.current = serializeFormDraft(fields, next)
    window.clearTimeout(timer.current)
    if (immediate) flush()
    else timer.current = window.setTimeout(flush, 350)
  }

  return {
    values, update, flush, loading, saveError, loadFailed,
    retry: () => loadFailed ? setAttempt(n => n + 1) : update(values, true),
  }
}

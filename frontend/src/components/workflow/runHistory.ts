export type RunFilter = 'all' | 'completed' | 'failed' | 'running' | 'waiting_input' | 'cancelled'

type Run = { id: number; workflow_id: number; state: string }

export function liveWorkflowRun<T extends Run>(runs: readonly T[], workflowId: number | null, current: T | null) {
  const live = (run: T) => run.workflow_id === workflowId &&
    ['queued', 'running', 'waiting_input', 'cancelling'].includes(run.state)
  return runs.reduce<T | null>((latest, item) => {
    if (current?.id === item.id || !live(item)) return latest
    return !latest || item.id > latest.id ? item : latest
  }, current && live(current) ? current : null)
}

export function runStatus(state: string) {
  switch (state.toLowerCase()) {
    case 'completed': case 'success': case 'succeeded': return 'completed'
    case 'error': case 'failed': return 'failed'
    case 'queued': case 'running': case 'cancelling': return 'running'
    case 'canceled': case 'cancelled': return 'cancelled'
    case 'waiting_input': return 'waiting_input'
    default: return 'unknown'
  }
}

export function selectRunHistory<T extends Run>(
  runs: readonly T[], workflowId: number | null, active: T | null, selectedId: number | null, filter: RunFilter,
) {
  const scoped = runs.filter(run => run.workflow_id === workflowId)
  // The launch response can arrive before the next history refresh.
  if (active && active.workflow_id === workflowId && !scoped.some(item => item.id === active.id)) {
    scoped.unshift(active)
  }
  const visibleRuns = scoped.filter(item => filter === 'all' || runStatus(item.state) === filter)
  const preview = visibleRuns.find(item => item.id === selectedId)
    ?? visibleRuns.find(item => item.id === active?.id)
    ?? visibleRuns[0] ?? null
  return { hasRuns: scoped.length > 0, visibleRuns, preview }
}

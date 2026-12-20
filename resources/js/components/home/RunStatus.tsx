import type { WorkflowRun } from '../workflow/workflowTypes'

type Status = WorkflowRun['state'] | 'ready'
const tones: Record<Status, string> = {
  ready: 'bg-violet-50 text-violet-700 dark:bg-violet-500/15 dark:text-violet-300',
  completed: 'bg-emerald-50 text-emerald-700 dark:bg-emerald-500/15 dark:text-emerald-300',
  failed: 'bg-red-50 text-red-700 dark:bg-red-500/15 dark:text-red-300',
  running: 'bg-blue-50 text-blue-700 dark:bg-blue-500/15 dark:text-blue-300',
  queued: 'bg-amber-50 text-amber-800 dark:bg-amber-500/15 dark:text-amber-300',
  waiting_input: 'bg-violet-50 text-violet-700 dark:bg-violet-500/15 dark:text-violet-300',
  cancelling: 'bg-amber-50 text-amber-800 dark:bg-amber-500/15 dark:text-amber-300',
  cancelled: 'bg-slate-100 text-slate-700 dark:bg-white/10 dark:text-slate-300',
}

export function RunStatus({ state = 'ready' }: { state?: Status }) {
  return (
    <span className={`inline-flex shrink-0 items-center whitespace-nowrap rounded-full px-2 py-1 text-[11px] font-bold capitalize ${tones[state] ?? tones.cancelled}`}>
      {state === 'waiting_input' ? 'Waiting for input' : state}
    </span>
  )
}

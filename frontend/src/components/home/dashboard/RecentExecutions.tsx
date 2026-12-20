import { ArrowRight, CheckCircle2, CircleX, Clock3, LoaderCircle } from 'lucide-react'
import type { ExecutionSummary } from '../../../types/home'
import { RunStatus } from '../RunStatus'

const state = {
  completed: { icon: CheckCircle2, className: 'text-emerald-600 dark:text-emerald-400' },
  failed: { icon: CircleX, className: 'text-red-500' },
  running: { icon: LoaderCircle, className: 'animate-spin text-blue-500' },
  queued: { icon: Clock3, className: 'text-amber-500' },
  waiting_input: { icon: Clock3, className: 'text-violet-500' },
  cancelling: { icon: LoaderCircle, className: 'animate-spin text-amber-500' },
  cancelled: { icon: CircleX, className: 'text-slate-400' },
}

const ago = (value: string) => {
  const seconds = Math.max(0, (Date.now() - Date.parse(value)) / 1000)
  if (!Number.isFinite(seconds)) return '—'
  if (seconds < 60) return 'just now'
  if (seconds < 3600) return `${Math.floor(seconds / 60)}m ago`
  if (seconds < 86400) return `${Math.floor(seconds / 3600)}h ago`
  return `${Math.floor(seconds / 86400)}d ago`
}

type Props = { executions: ExecutionSummary[]; loading: boolean; searching: boolean }

export function ExecutionList({ executions, loading, searching }: Props) {
  if (loading) return (
    <div className="grid gap-2">
      {Array.from({ length: 4 }, (_, index) => <div key={index} className="h-16 animate-pulse rounded-xl bg-slate-100 dark:bg-white/5" />)}
    </div>
  )
  if (!executions.length) return (
    <div className="grid justify-items-center gap-2 py-8 text-center text-sm text-slate-600 dark:text-slate-400">
      <Clock3 size={20} />
      <p>{searching ? 'No matching executions' : 'Run a workflow to see its progress here.'}</p>
    </div>
  )
  return (
    <div className="divide-y divide-slate-100 dark:divide-white/8">
      {executions.map(execution => {
        const display = state[execution.state] ?? state.cancelled
        const Icon = display.icon
        return (
          <article key={`${execution.projectId}-${execution.id}`} className="flex min-w-0 items-center gap-2 py-3 sm:gap-3">
            <Icon size={20} className={`hidden shrink-0 sm:block ${display.className}`} />
            <div className="min-w-0 flex-1">
              <strong className="block truncate text-sm" title={execution.workflowName}>{execution.workflowName}</strong>
              <div className="mt-0.5 flex gap-1 text-xs text-slate-500 dark:text-slate-400">
                <span className="truncate">{execution.projectName}</span>
                <time className="shrink-0" dateTime={execution.created_at} title={new Date(execution.created_at).toLocaleString()}>· {ago(execution.created_at)}</time>
              </div>
            </div>
            <RunStatus state={execution.state} />
          </article>
        )
      })}
    </div>
  )
}

export function RecentExecutions({ onView, ...props }: Props & { onView: () => void }) {
  return (
    <section className="h-full rounded-2xl border border-slate-200 bg-white p-4 sm:p-5 dark:border-white/10 dark:bg-white/[.035]">
      <div className="mb-2 flex flex-wrap items-center justify-between gap-1">
        <h2 className="font-display text-base font-extrabold">Recent executions</h2>
        <button type="button" onClick={onView} aria-label="View all recent executions"
          className="flex items-center gap-1 text-xs font-bold text-violet-700 dark:text-violet-300">
          View all <ArrowRight size={14} />
        </button>
      </div>
      <ExecutionList {...props} executions={props.executions.slice(0, 5)} />
    </section>
  )
}

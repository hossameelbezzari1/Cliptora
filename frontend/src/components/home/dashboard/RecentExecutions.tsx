import { CheckCircle2, CircleX, Clock3, LoaderCircle } from 'lucide-react'
import type { ExecutionSummary } from '../../../types/home'

const state = {
  completed: { icon: CheckCircle2, className: 'text-emerald-600 dark:text-emerald-400' },
  failed: { icon: CircleX, className: 'text-red-500' },
  running: { icon: LoaderCircle, className: 'animate-spin text-blue-500' },
  queued: { icon: Clock3, className: 'text-amber-500' },
  cancelling: { icon: LoaderCircle, className: 'animate-spin text-amber-500' },
  cancelled: { icon: CircleX, className: 'text-slate-400' },
}
const ago = (value: string) => {
  const seconds = Math.max(0, (Date.now() - Date.parse(value)) / 1000)
  if (seconds < 60) return 'just now'
  if (seconds < 3600) return `${Math.floor(seconds / 60)}m ago`
  if (seconds < 86400) return `${Math.floor(seconds / 3600)}h ago`
  return `${Math.floor(seconds / 86400)}d ago`
}
export function RecentExecutions({ executions, loading }: { executions: ExecutionSummary[]; loading: boolean }) {
  return <section className="rounded-2xl border border-slate-200 bg-white p-5 shadow-[0_8px_30px_rgba(76,29,149,.05)] dark:border-white/8 dark:bg-white/[.035]">
    <div className="mb-2 flex items-center justify-between"><h2 className="font-display text-base font-extrabold">Recent executions</h2><span className="text-xs font-semibold text-violet-600 dark:text-violet-300">Latest activity</span></div>
    {loading ? <div className="grid gap-2">{Array.from({ length: 4 }).map((_, index) => <div key={index} className="h-16 animate-pulse rounded-xl bg-slate-100 dark:bg-white/5" />)}</div> : executions.length ? <div className="divide-y divide-slate-100 dark:divide-white/8">{executions.slice(0, 5).map(execution => { const display = state[execution.state]; const Icon = display.icon; return <article key={`${execution.projectId}-${execution.id}`} className="flex items-center gap-3 py-3"><Icon size={22} className={`shrink-0 ${display.className}`} /><div className="min-w-0 flex-1"><strong className="block truncate text-sm">{execution.workflowName}</strong><span className="block truncate text-xs text-slate-500 dark:text-slate-400">{execution.projectName} · <span className="capitalize">{execution.state}</span></span></div><time className="shrink-0 text-[11px] text-slate-400">{ago(execution.created_at)}</time></article> })}</div> : <div className="grid min-h-48 place-items-center text-center"><div><PlayCircleIcon /><p className="mt-3 text-sm font-semibold">No executions yet</p><span className="text-xs text-slate-500">Run a workflow to see it here.</span></div></div>}
  </section>
}
function PlayCircleIcon() { return <span className="mx-auto grid size-11 place-items-center rounded-xl bg-violet-100 text-violet-700 dark:bg-violet-500/15 dark:text-violet-300"><Clock3 size={20} /></span> }

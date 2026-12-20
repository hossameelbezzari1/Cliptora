import { Play, Workflow } from 'lucide-react'
import type { WorkflowSummary } from '../../../types/home'
import { CardActions } from '../CardActions'
import { RunStatus } from '../RunStatus'

type Props = {
  workflow: WorkflowSummary
  busy: boolean
  running: boolean
  onOpen: () => void
  onRun: () => void
  onEdit: () => void
  onDuplicate: () => void
  onDelete: () => void
}

export function WorkflowCard({ workflow, busy, running, onOpen, onRun, ...actions }: Props) {
  return (
    <article className="relative flex min-w-0 flex-col rounded-2xl border border-slate-200 bg-white p-4 shadow-sm transition-colors hover:border-violet-300 focus-within:z-10 sm:p-5 dark:border-white/10 dark:bg-white/[.035] dark:hover:border-violet-500/40">
      <div className="flex flex-1 items-start gap-2 sm:gap-3">
        <span className="grid size-11 shrink-0 place-items-center rounded-xl bg-violet-100 text-violet-700 dark:bg-violet-500/15 dark:text-violet-300">
          <Workflow size={21} />
        </span>
        <button type="button" onClick={onOpen} className="min-w-0 flex-1 text-left hover:text-violet-700 dark:hover:text-violet-300">
          <strong className="line-clamp-2 break-words font-display text-base font-extrabold" title={workflow.name}>{workflow.name}</strong>
          <span className="mt-1 block truncate text-xs text-slate-500 dark:text-slate-400" title={workflow.projectName}>{workflow.projectName}</span>
        </button>
        <CardActions name={workflow.name} busy={busy || running} {...actions} />
      </div>
      <div className="mt-5 grid grid-cols-3 gap-2 text-center">
        <Metric value={workflow.nodes.length} label="Nodes" />
        <Metric value={workflow.runCount} label="Recent runs" />
        <Metric value={`v${workflow.version ?? 1}`} label="Version" />
      </div>
      <div className="mt-4 flex items-center justify-between gap-2">
        <div className="flex min-w-0 flex-wrap items-center gap-2">
          <RunStatus state={workflow.lastRun?.state} />
          <span className="text-xs text-slate-500 dark:text-slate-400">{workflow.triggerType}</span>
        </div>
        <button type="button" disabled={busy || running} onClick={onRun} aria-label={`Run ${workflow.name}`}
          className="inline-flex min-h-10 shrink-0 items-center gap-2 rounded-xl border border-violet-200 px-3 text-xs font-bold text-violet-700 hover:bg-violet-50 dark:border-violet-500/30 dark:text-violet-300 dark:hover:bg-violet-500/10">
          <Play size={15} fill="currentColor" /> {running ? 'Starting…' : 'Run'}
        </button>
      </div>
    </article>
  )
}

function Metric({ value, label }: { value: string | number; label: string }) {
  return (
    <span className="rounded-xl bg-slate-50 py-2 dark:bg-white/5">
      <strong className="block text-sm">{value}</strong>
      <small className="text-[11px] text-slate-600 dark:text-slate-400">{label}</small>
    </span>
  )
}

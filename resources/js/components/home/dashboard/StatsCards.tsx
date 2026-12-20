import { Check, FolderKanban, PlayCircle, Workflow } from 'lucide-react'
import type { HomeStats } from '../../../types/home'

export function StatsCards({ stats, loading }: { stats: HomeStats; loading: boolean }) {
  const items = [
    { label: 'Projects', value: stats.projects, icon: FolderKanban, tone: 'bg-violet-100 text-violet-700 dark:bg-violet-500/15 dark:text-violet-300' },
    { label: 'Workflows', value: stats.workflows, icon: Workflow, tone: 'bg-blue-100 text-blue-700 dark:bg-blue-500/15 dark:text-blue-300' },
    { label: 'Recent runs', value: stats.executions, icon: PlayCircle, tone: 'bg-cyan-100 text-cyan-800 dark:bg-cyan-500/15 dark:text-cyan-300' },
    { label: 'Success rate', value: stats.executions ? `${stats.successRate}%` : '—', icon: Check, tone: 'bg-emerald-100 text-emerald-700 dark:bg-emerald-500/15 dark:text-emerald-300' },
  ]
  return (
    <div className="grid grid-cols-2 gap-2 sm:gap-4 md:grid-cols-4" aria-label="Workspace statistics">
      {items.map(item => (
        <article key={item.label} className="flex min-w-0 items-center justify-between gap-1 rounded-2xl border border-slate-200 bg-white p-3 shadow-sm sm:p-4 dark:border-white/10 dark:bg-white/[.035]">
          <div>
            <span className="block text-xs font-semibold text-slate-600 sm:text-sm dark:text-slate-300">{item.label}</span>
            {loading ? <div className="mt-1 h-7 w-12 animate-pulse rounded bg-slate-200 dark:bg-white/10" /> : (
              <strong className="mt-1 block font-display text-2xl font-extrabold tabular-nums">{item.value}</strong>
            )}
          </div>
          <span className={`hidden size-8 shrink-0 place-items-center rounded-xl min-[360px]:grid sm:size-10 ${item.tone}`}>
            <item.icon className="size-4 sm:size-5" />
          </span>
        </article>
      ))}
    </div>
  )
}

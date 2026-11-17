import { Check, FolderKanban, PlayCircle, Workflow } from 'lucide-react'
import type { HomeStats } from '../../../types/home'

export function StatsCards({ stats, loading }: { stats: HomeStats; loading: boolean }) {
  const items = [
    { label: 'Projects', value: stats.projects, helper: 'Creative workspaces', icon: FolderKanban, tone: 'bg-violet-100 text-violet-700 dark:bg-violet-500/15 dark:text-violet-300' },
    { label: 'Workflows', value: stats.workflows, helper: 'Saved automations', icon: Workflow, tone: 'bg-blue-100 text-blue-700 dark:bg-blue-500/15 dark:text-blue-300' },
    { label: 'Executions', value: stats.executions, helper: 'Across all projects', icon: PlayCircle, tone: 'bg-emerald-100 text-emerald-700 dark:bg-emerald-500/15 dark:text-emerald-300' },
    { label: 'Success rate', value: `${stats.successRate}%`, helper: `${stats.successfulExecutions} completed`, icon: Check, tone: 'bg-fuchsia-100 text-fuchsia-700 dark:bg-fuchsia-500/15 dark:text-fuchsia-300' },
  ]
  return <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
    {items.map(item => <article key={item.label} className="rounded-2xl border border-slate-200 bg-white p-4 shadow-[0_8px_30px_rgba(76,29,149,.05)] dark:border-white/8 dark:bg-white/[.035]">
      {loading ? <div className="animate-pulse"><div className="mb-4 size-11 rounded-xl bg-slate-200 dark:bg-white/10" /><div className="h-7 w-20 rounded bg-slate-200 dark:bg-white/10" /><div className="mt-2 h-3 w-28 rounded bg-slate-100 dark:bg-white/5" /></div> : <div className="flex items-start gap-4"><span className={`grid size-11 shrink-0 place-items-center rounded-xl ${item.tone}`}><item.icon size={22} /></span><div><span className="text-sm font-semibold text-slate-600 dark:text-slate-300">{item.label}</span><strong className="mt-0.5 block font-display text-2xl font-extrabold">{item.value}</strong><span className="text-xs text-slate-500 dark:text-slate-400">{item.helper}</span></div></div>}
    </article>)}
  </div>
}

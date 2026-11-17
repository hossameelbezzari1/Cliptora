import { FolderKanban, LayoutDashboard, Workflow } from 'lucide-react'
import type { HomeTab } from '../../types/home'

const tabs = [
  { value: 'dashboard' as const, label: 'Dashboard', icon: LayoutDashboard },
  { value: 'projects' as const, label: 'Projects', icon: FolderKanban },
  { value: 'workflows' as const, label: 'Workflows', icon: Workflow },
]
export function HomeTabs({ active, onChange }: { active: HomeTab; onChange: (tab: HomeTab) => void }) {
  return <div className="flex gap-1 overflow-x-auto border-b border-slate-200 dark:border-white/10" role="tablist" aria-label="Home views">
    {tabs.map(tab => { const Icon = tab.icon; const selected = tab.value === active; return <button key={tab.value} role="tab" aria-selected={selected} onClick={() => onChange(tab.value)} className={`relative flex min-h-12 items-center gap-2 px-4 text-sm font-bold transition ${selected ? 'text-violet-700 dark:text-violet-300' : 'text-slate-500 hover:text-slate-900 dark:text-slate-400 dark:hover:text-white'}`}><Icon size={18} />{tab.label}{selected && <span className="absolute inset-x-2 bottom-0 h-0.5 rounded-full bg-violet-600" />}</button> })}
  </div>
}

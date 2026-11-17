import { Film, FolderKanban, HelpCircle, Home, Image, Layers3, PlayCircle, Settings, Workflow, X } from 'lucide-react'
import { Link } from 'react-router-dom'
import type { HomeTab } from '../../types/home'

type Props = { active: HomeTab; open: boolean; onClose: () => void; onTab: (tab: HomeTab) => void }

const main = [
  { label: 'Home', icon: Home, tab: 'dashboard' as const },
  { label: 'Projects', icon: FolderKanban, tab: 'projects' as const },
  { label: 'Workflows', icon: Workflow, tab: 'workflows' as const },
  { label: 'Executions', icon: PlayCircle, tab: 'dashboard' as const },
  { label: 'Media', icon: Image, tab: 'projects' as const },
  { label: 'Templates', icon: Layers3, tab: 'workflows' as const },
]

export function HomeSidebar({ active, open, onClose, onTab }: Props) {
  return <>
    {open && <button aria-label="Close navigation" className="fixed inset-0 z-40 bg-slate-950/40 backdrop-blur-sm lg:hidden" onClick={onClose} />}
    <aside className={`fixed inset-y-0 left-0 z-50 flex w-64 flex-col border-r border-violet-100 bg-white/95 p-4 shadow-2xl transition-transform dark:border-white/8 dark:bg-[#111019]/95 lg:sticky lg:top-0 lg:h-dvh lg:w-60 lg:translate-x-0 lg:shadow-none ${open ? 'translate-x-0' : '-translate-x-full'}`}>
      <div className="flex h-14 items-center justify-between px-2">
        <Link to="/dashboard" className="flex items-center gap-3" onClick={onClose}>
          <img src="/assets/logo.png" alt="CLIPTORA" className="size-10 rounded-xl object-contain" />
          <span className="font-display text-lg font-extrabold tracking-tight">CLIPTORA</span>
          <span className="rounded-full border border-violet-300 bg-violet-50 px-2 py-0.5 text-[10px] font-bold text-violet-700 dark:border-violet-700 dark:bg-violet-950/50 dark:text-violet-300">v0.9</span>
        </Link>
        <button className="rounded-lg p-2 text-slate-500 hover:bg-slate-100 dark:hover:bg-white/8 lg:hidden" onClick={onClose} aria-label="Close menu"><X size={18} /></button>
      </div>
      <nav className="mt-6 grid gap-1" aria-label="Workspace">
        {main.map(item => {
          const Icon = item.icon
          const selected = active === item.tab && (item.label === 'Home' || item.label.toLowerCase() === active)
          return <button key={item.label} type="button" onClick={() => { onTab(item.tab); onClose() }} className={`flex min-h-11 items-center gap-3 rounded-xl px-3 text-left text-sm font-semibold transition ${selected ? 'bg-violet-100 text-violet-700 dark:bg-violet-500/15 dark:text-violet-300' : 'text-slate-600 hover:bg-slate-100 hover:text-slate-950 dark:text-slate-300 dark:hover:bg-white/7 dark:hover:text-white'}`}>
            <Icon size={19} strokeWidth={2} />{item.label}
          </button>
        })}
      </nav>
      <div className="mt-5 border-t border-slate-200 dark:border-white/10" />
      <div className="mt-auto grid gap-1">
        <Link to="/settings" className="flex min-h-11 items-center gap-3 rounded-xl px-3 text-sm font-semibold text-slate-600 hover:bg-slate-100 dark:text-slate-300 dark:hover:bg-white/7"><Settings size={19} />Settings</Link>
        <a href="mailto:support@cliptora.local" className="flex min-h-11 items-center gap-3 rounded-xl px-3 text-sm font-semibold text-slate-600 hover:bg-slate-100 dark:text-slate-300 dark:hover:bg-white/7"><HelpCircle size={19} />Help</a>
        <div className="mt-3 flex items-center gap-3 rounded-2xl bg-violet-50 p-3 dark:bg-violet-500/10"><span className="grid size-9 place-items-center rounded-xl bg-violet-600 text-white"><Film size={17} /></span><div><strong className="block text-xs">Create with confidence</strong><span className="text-[10px] text-slate-500 dark:text-slate-400">Your media stays private.</span></div></div>
      </div>
    </aside>
  </>
}

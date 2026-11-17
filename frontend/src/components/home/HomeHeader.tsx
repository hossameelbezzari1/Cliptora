import { Bell, ChevronDown, LogOut, Menu, Search, Settings, UserRound } from 'lucide-react'
import { useEffect, useRef, useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { useAuth } from '../../app/AuthProvider'
import { ThemeToggle } from '../common/ThemeToggle'

type Props = { query: string; onQuery: (value: string) => void; onMenu: () => void }

export function HomeHeader({ query, onQuery, onMenu }: Props) {
  const { user, logout } = useAuth()
  const navigate = useNavigate()
  const [accountOpen, setAccountOpen] = useState(false)
  const input = useRef<HTMLInputElement>(null)
  useEffect(() => {
    const handler = (event: KeyboardEvent) => {
      if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === 'k') { event.preventDefault(); input.current?.focus() }
    }
    window.addEventListener('keydown', handler)
    return () => window.removeEventListener('keydown', handler)
  }, [])
  return <header className="sticky top-0 z-30 flex h-18 items-center gap-3 border-b border-violet-100 bg-white/80 px-4 backdrop-blur-xl dark:border-white/8 dark:bg-[#0e0d16]/80 sm:px-6">
    <button className="rounded-xl p-2 text-slate-600 hover:bg-slate-100 dark:text-slate-300 dark:hover:bg-white/8 lg:hidden" onClick={onMenu} aria-label="Open menu"><Menu size={22} /></button>
    <label className="mx-auto flex h-11 w-full max-w-2xl items-center gap-3 rounded-2xl border border-slate-200 bg-white px-4 shadow-sm transition focus-within:border-violet-400 focus-within:ring-4 focus-within:ring-violet-100 dark:border-white/10 dark:bg-white/5 dark:focus-within:ring-violet-500/10">
      <Search size={18} className="shrink-0 text-slate-400" />
      <span className="sr-only">Search projects, workflows, or executions</span>
      <input ref={input} value={query} onChange={event => onQuery(event.target.value)} className="min-w-0 flex-1 bg-transparent text-sm outline-none placeholder:text-slate-400" placeholder="Search projects, workflows, or executions…" />
      <kbd className="hidden rounded-lg border border-slate-200 bg-slate-50 px-2 py-1 text-[11px] text-slate-500 dark:border-white/10 dark:bg-white/5 dark:text-slate-400 sm:block">Ctrl K</kbd>
    </label>
    <ThemeToggle compact />
    <button className="relative hidden size-10 place-items-center rounded-xl text-slate-600 hover:bg-slate-100 dark:text-slate-300 dark:hover:bg-white/8 sm:grid" aria-label="Notifications"><Bell size={20} /><span className="absolute right-2 top-2 size-2 rounded-full bg-violet-600 ring-2 ring-white dark:ring-[#0e0d16]" /></button>
    <div className="relative">
      <button onClick={() => setAccountOpen(value => !value)} className="flex items-center gap-2 rounded-xl p-1.5 hover:bg-slate-100 dark:hover:bg-white/8" aria-expanded={accountOpen} aria-label="Account menu">
        <span className="grid size-9 place-items-center rounded-full bg-violet-600 text-sm font-bold text-white">{(user?.display_name || 'U').slice(0, 1).toUpperCase()}</span><ChevronDown size={15} className="hidden sm:block" />
      </button>
      {accountOpen && <div className="absolute right-0 top-13 w-64 rounded-2xl border border-slate-200 bg-white p-2 shadow-2xl dark:border-white/10 dark:bg-[#1a1824]">
        <div className="border-b border-slate-100 px-3 py-2 dark:border-white/8"><strong className="block truncate text-sm">{user?.display_name}</strong><span className="block truncate text-xs text-slate-500 dark:text-slate-400">{user?.email}</span></div>
        <Link to="/profile" className="mt-1 flex items-center gap-2 rounded-xl p-3 text-sm hover:bg-slate-100 dark:hover:bg-white/8"><UserRound size={16} />Profile</Link>
        <Link to="/settings" className="flex items-center gap-2 rounded-xl p-3 text-sm hover:bg-slate-100 dark:hover:bg-white/8"><Settings size={16} />Settings</Link>
        <button className="flex w-full items-center gap-2 rounded-xl p-3 text-left text-sm text-red-600 hover:bg-red-50 dark:text-red-300 dark:hover:bg-red-500/10" onClick={async () => { await logout(); navigate('/login') }}><LogOut size={16} />Log out</button>
      </div>}
    </div>
  </header>
}

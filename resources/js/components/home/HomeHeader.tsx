import { ChevronDown, History, LogOut, Menu, Search, Settings, UserRound, X } from 'lucide-react'
import { useEffect, useRef, useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { useAuth } from '../../app/AuthProvider'
import type { HomeTab } from '../../types/home'
import { ThemeToggle } from '../common/ThemeToggle'

type Props = {
  active: HomeTab
  query: string
  onQuery: (value: string) => void
  onMenu: () => void
  onExecutions: () => void
}

export function HomeHeader({ active, query, onQuery, onMenu, onExecutions }: Props) {
  const { user, logout } = useAuth()
  const navigate = useNavigate()
  const [accountOpen, setAccountOpen] = useState(false)
  const [logoutError, setLogoutError] = useState(false)
  const input = useRef<HTMLInputElement>(null)
  const account = useRef<HTMLDivElement>(null)
  const trigger = useRef<HTMLButtonElement>(null)
  const label = active === 'dashboard' ? 'Search projects, workflows, or executions' : `Search ${active}`

  useEffect(() => {
    function onKey(event: KeyboardEvent) {
      if (document.querySelector('dialog[open]')) return
      if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === 'k') {
        event.preventDefault()
        input.current?.focus()
      }
      if (event.key === 'Escape' && accountOpen) {
        setAccountOpen(false)
        trigger.current?.focus()
      }
    }
    function outside(event: Event) {
      if (event.target instanceof Node && !account.current?.contains(event.target)) setAccountOpen(false)
    }
    document.addEventListener('keydown', onKey)
    document.addEventListener('pointerdown', outside)
    document.addEventListener('focusin', outside)
    return () => {
      document.removeEventListener('keydown', onKey)
      document.removeEventListener('pointerdown', outside)
      document.removeEventListener('focusin', outside)
    }
  }, [accountOpen])

  async function handleLogout() {
    setLogoutError(false)
    try {
      await logout()
      navigate('/login', { replace: true })
    } catch {
      setLogoutError(true)
    }
  }

  return (
    <header className="sticky top-0 z-30 flex h-16 items-center gap-1.5 border-b border-slate-200 bg-white/95 px-2 backdrop-blur-xl sm:h-18 sm:gap-3 sm:px-6 dark:border-white/10 dark:bg-[#111019]/95">
      <button type="button" onClick={onMenu} aria-label="Open menu" className="grid size-10 shrink-0 place-items-center rounded-xl text-slate-600 hover:bg-slate-100 lg:hidden dark:text-slate-300 dark:hover:bg-white/8">
        <Menu size={22} />
      </button>
      <div className="mr-auto flex h-11 min-w-0 max-w-2xl flex-1 items-center gap-2 rounded-xl border border-slate-200 bg-slate-50 px-2 transition focus-within:border-violet-400 focus-within:ring-2 focus-within:ring-violet-500/15 sm:gap-3 sm:px-4 dark:border-white/10 dark:bg-white/5">
        <Search size={17} className="shrink-0 text-slate-500 dark:text-slate-400" />
        <input ref={input} type="search" aria-label={label} autoComplete="off" spellCheck={false} value={query}
          onChange={event => onQuery(event.target.value)} placeholder="Search…" title={label}
          className="min-w-0 flex-1 bg-transparent text-base outline-none placeholder:text-slate-500 sm:text-sm dark:placeholder:text-slate-400 [&::-webkit-search-cancel-button]:hidden" />
        {query && (
          <button type="button" onClick={() => { onQuery(''); input.current?.focus() }} aria-label="Clear search"
            className="grid size-8 shrink-0 place-items-center rounded-lg text-slate-500 hover:bg-slate-200 dark:text-slate-300 dark:hover:bg-white/10">
            <X size={16} />
          </button>
        )}
        <kbd className="hidden shrink-0 rounded-lg border border-slate-200 bg-white px-2 py-1 text-[11px] text-slate-500 sm:block dark:border-white/10 dark:bg-white/5 dark:text-slate-400">Ctrl K</kbd>
      </div>
      <ThemeToggle compact />
      <button type="button" aria-label="Execution history" title="Execution history" onClick={onExecutions}
        className="hidden size-10 place-items-center rounded-xl text-slate-600 hover:bg-slate-100 sm:grid dark:text-slate-300 dark:hover:bg-white/8">
        <History size={20} />
      </button>
      <div ref={account} className="relative shrink-0">
        <button ref={trigger} type="button" onClick={() => setAccountOpen(value => !value)}
          aria-expanded={accountOpen} aria-label="Account menu" className="flex items-center gap-2 rounded-xl p-1 hover:bg-slate-100 dark:hover:bg-white/8">
          <span className="grid size-9 place-items-center rounded-full bg-violet-600 text-sm font-bold text-white">
            {(user?.display_name || 'U').slice(0, 1).toUpperCase()}
          </span>
          <ChevronDown size={15} className="hidden sm:block" />
        </button>
        {accountOpen && (
          <div className="absolute right-0 top-13 z-50 w-64 rounded-2xl border border-slate-200 bg-white p-2 shadow-2xl dark:border-white/10 dark:bg-[#1a1824]">
            <div className="border-b border-slate-100 px-3 py-2 dark:border-white/8">
              <strong className="block truncate text-sm">{user?.display_name}</strong>
              <span className="block truncate text-xs text-slate-500 dark:text-slate-400">{user?.email}</span>
            </div>
            <Link to="/profile" className="mt-1 flex items-center gap-2 rounded-xl p-3 text-sm hover:bg-slate-100 dark:hover:bg-white/8"><UserRound size={16} /> Profile</Link>
            <Link to="/settings" className="flex items-center gap-2 rounded-xl p-3 text-sm hover:bg-slate-100 dark:hover:bg-white/8"><Settings size={16} /> Settings</Link>
            <button type="button" onClick={handleLogout} className="flex w-full items-center gap-2 rounded-xl p-3 text-left text-sm text-red-600 hover:bg-red-50 dark:text-red-300 dark:hover:bg-red-500/10">
              <LogOut size={16} /> Log out
            </button>
            {logoutError && <p role="alert" className="px-3 text-xs text-red-700 dark:text-red-300">Could not log out. Try again.</p>}
          </div>
        )}
      </div>
    </header>
  )
}

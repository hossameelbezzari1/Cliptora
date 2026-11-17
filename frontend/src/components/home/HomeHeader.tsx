
import {
  Bell,
  ChevronDown,
  LogOut,
  Menu,
  Search,
  Settings,
  UserRound,
  X,
} from 'lucide-react'
import {
  useEffect,
  useLayoutEffect,
  useRef,
  useState,
} from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { useAuth } from '../../app/AuthProvider'
import { ThemeToggle } from '../common/ThemeToggle'

type Props = {
  query: string
  onQuery: (value: string) => void
  onMenu: () => void
}

type SearchFocusSnapshot = {
  pathname: string
  savedAt: number
  caret: number | null
}

// Preserve search focus across an unexpected
// remount caused by an ancestor component.
let pendingSearchFocus: SearchFocusSnapshot | null = null

export function HomeHeader({
  query,
  onQuery,
  onMenu,
}: Props) {
  const { user, logout } = useAuth()
  const navigate = useNavigate()

  const [accountOpen, setAccountOpen] = useState(false)

  const input = useRef<HTMLInputElement>(null)
  const searchFocused = useRef(false)
  const lastInputAt = useRef(0)
  const lastCaret = useRef<number | null>(null)

  // Restore focus if the header has been remounted
  // immediately after typing in the search field.
  useLayoutEffect(() => {
    const snapshot = pendingSearchFocus

    if (
      snapshot &&
      snapshot.pathname === window.location.pathname &&
      Date.now() - snapshot.savedAt < 1500
    ) {
      const element = input.current

      if (element) {
        element.focus({ preventScroll: true })

        if (snapshot.caret !== null) {
          const position = Math.min(
            snapshot.caret,
            element.value.length,
          )

          try {
            element.setSelectionRange(
              position,
              position,
            )
          } catch {
            // Some input environments may not support
            // programmatic selection.
          }
        }
      }
    }

    pendingSearchFocus = null

    return () => {
      if (
        searchFocused.current &&
        Date.now() - lastInputAt.current < 1500
      ) {
        pendingSearchFocus = {
          pathname: window.location.pathname,
          savedAt: Date.now(),
          caret: lastCaret.current,
        }
      }
    }
  }, [])

  // Ctrl+K / Cmd+K focuses global search.
  useEffect(() => {
    const handler = (event: KeyboardEvent) => {
      if (
        (event.ctrlKey || event.metaKey) &&
        event.key.toLowerCase() === 'k'
      ) {
        event.preventDefault()
        input.current?.focus()
      }
    }

    window.addEventListener('keydown', handler)

    return () => {
      window.removeEventListener('keydown', handler)
    }
  }, [])

  const handleSearchChange = (
    value: string,
    caret: number | null,
  ) => {
    lastInputAt.current = Date.now()
    lastCaret.current = caret
    onQuery(value)
  }

  const clearSearch = () => {
    handleSearchChange('', 0)
    input.current?.focus()
  }

  const handleLogout = async () => {
    await logout()
    navigate('/login')
  }

  return (
    <header className="sticky top-0 z-30 flex h-18 items-center gap-3 border-b border-violet-100 bg-white/80 px-4 backdrop-blur-xl dark:border-white/8 dark:bg-[#0e0d16]/80 sm:px-6">

      {/* Mobile Menu */}
      <button
        type="button"
        onClick={onMenu}
        aria-label="Open menu"
        className="rounded-xl p-2 text-slate-600 hover:bg-slate-100 dark:text-slate-300 dark:hover:bg-white/8 lg:hidden"
      >
        <Menu size={22} />
      </button>

      {/* Global Search */}
      <div className="mx-auto flex h-11 w-full max-w-2xl items-center gap-3 rounded-2xl border border-slate-200 bg-white px-4 shadow-sm transition focus-within:border-violet-400 focus-within:ring-4 focus-within:ring-violet-100 dark:border-white/10 dark:bg-white/5 dark:focus-within:ring-violet-500/10">

        <Search
          size={18}
          className="shrink-0 text-slate-400"
        />

        <input
          ref={input}
          type="search"
          aria-label="Search projects, workflows, or executions"
          autoComplete="off"
          spellCheck={false}
          value={query}
          onFocus={() => {
            searchFocused.current = true
          }}
          onBlur={() => {
            searchFocused.current = false
          }}
          onChange={event => {
            handleSearchChange(
              event.currentTarget.value,
              event.currentTarget.selectionStart,
            )
          }}
          onKeyDown={event => {
            if (event.key === 'Escape' && query) {
              event.preventDefault()
              clearSearch()
            }
          }}
          placeholder="Search projects, workflows, or executions…"
          className="min-w-0 flex-1 bg-transparent text-sm text-slate-900 outline-none placeholder:text-slate-400 dark:text-white [&::-webkit-search-cancel-button]:hidden"
        />

        {query.length > 0 && (
          <button
            type="button"
            onClick={clearSearch}
            aria-label="Clear global search"
            title="Clear search"
            className="grid size-7 shrink-0 place-items-center rounded-lg text-slate-400 transition-colors hover:bg-slate-100 hover:text-slate-700 dark:hover:bg-white/10 dark:hover:text-white"
          >
            <X size={16} />
          </button>
        )}

        <kbd className="hidden shrink-0 rounded-lg border border-slate-200 bg-slate-50 px-2 py-1 text-[11px] text-slate-500 dark:border-white/10 dark:bg-white/5 dark:text-slate-400 sm:block">
          Ctrl K
        </kbd>
      </div>

      {/* Theme */}
      <ThemeToggle compact />

      {/* Notifications */}
      <button
        type="button"
        aria-label="Notifications"
        className="relative hidden size-10 place-items-center rounded-xl text-slate-600 hover:bg-slate-100 dark:text-slate-300 dark:hover:bg-white/8 sm:grid"
      >
        <Bell size={20} />

        <span className="absolute right-2 top-2 size-2 rounded-full bg-violet-600 ring-2 ring-white dark:ring-[#0e0d16]" />
      </button>

      {/* Account */}
      <div className="relative">

        <button
          type="button"
          onClick={() =>
            setAccountOpen(value => !value)
          }
          aria-expanded={accountOpen}
          aria-label="Account menu"
          className="flex items-center gap-2 rounded-xl p-1.5 hover:bg-slate-100 dark:hover:bg-white/8"
        >
          <span className="grid size-9 place-items-center rounded-full bg-violet-600 text-sm font-bold text-white">
            {(user?.display_name || 'U')
              .slice(0, 1)
              .toUpperCase()}
          </span>

          <ChevronDown
            size={15}
            className="hidden sm:block"
          />
        </button>

        {accountOpen && (
          <div className="absolute right-0 top-13 z-50 w-64 rounded-2xl border border-slate-200 bg-white p-2 shadow-2xl dark:border-white/10 dark:bg-[#1a1824]">

            <div className="border-b border-slate-100 px-3 py-2 dark:border-white/8">
              <strong className="block truncate text-sm">
                {user?.display_name}
              </strong>

              <span className="block truncate text-xs text-slate-500 dark:text-slate-400">
                {user?.email}
              </span>
            </div>

            <Link
              to="/profile"
              onClick={() => setAccountOpen(false)}
              className="mt-1 flex items-center gap-2 rounded-xl p-3 text-sm hover:bg-slate-100 dark:hover:bg-white/8"
            >
              <UserRound size={16} />
              Profile
            </Link>

            <Link
              to="/settings"
              onClick={() => setAccountOpen(false)}
              className="flex items-center gap-2 rounded-xl p-3 text-sm hover:bg-slate-100 dark:hover:bg-white/8"
            >
              <Settings size={16} />
              Settings
            </Link>

            <button
              type="button"
              onClick={() => void handleLogout()}
              className="flex w-full items-center gap-2 rounded-xl p-3 text-left text-sm text-red-600 hover:bg-red-50 dark:text-red-300 dark:hover:bg-red-500/10"
            >
              <LogOut size={16} />
              Log out
            </button>

          </div>
        )}
      </div>

    </header>
  )
}

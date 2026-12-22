import {
  useEffect,
  useRef,
  useState,
  type ReactNode,
} from 'react'

import {
  ChevronDown,
  FolderOpen,
  LogOut,
  Settings,
  UserRound,
  WandSparkles,
} from 'lucide-react'

import {
  Link,
  useNavigate,
} from 'react-router-dom'

import { useAuth } from '../../app/AuthProvider'

import { Logo } from './Logo'
import { ThemeToggle } from './ThemeToggle'

import type { Project } from '../../types/index'

// ==================================================
// Types
// ==================================================

type HeaderProps = {
  project?: Project
  saveStatus?: string
  editorTools?: ReactNode
}

// ==================================================
// Shared styles
// ==================================================

const iconButton = `
  inline-flex h-9 w-9 shrink-0
  items-center justify-center

  rounded-md

  border-0
  bg-transparent
  shadow-none

  text-[#747b87]
  dark:text-[#a1a7b3]

  outline-none

  transition-colors duration-150

  hover:bg-gray-500/[0.07]
  dark:hover:bg-white/[0.06]

  hover:text-violet-600
  dark:hover:text-violet-400

  focus-visible:ring-2
  focus-visible:ring-violet-500/40

  disabled:cursor-not-allowed
  disabled:opacity-40
`

const menuItem = `
  flex h-9 w-full min-w-0
  items-center gap-2.5

  rounded-md

  border-0
  bg-transparent

  px-2.5

  text-left text-xs

  text-gray-700
  dark:text-gray-300

  transition-colors duration-150

  hover:bg-gray-500/[0.07]
  dark:hover:bg-white/[0.06]

  hover:text-violet-600
  dark:hover:text-violet-300
`

// ==================================================
// Header separator
// ==================================================

function HeaderSeparator({
  className = '',
}: {
  className?: string
}) {
  return (
    <span
      aria-hidden="true"

      className={`
        h-6 w-px shrink-0

        bg-gray-300/60
        dark:bg-white/10

        ${className}
      `}
    />
  )
}

// ==================================================
// Save status
// ==================================================

function SaveIndicator({
  status,
}: {
  status: string
}) {
  const saving = status === 'saving'
  const failed = status === 'error'

  return (
    <span
      role="status"
      aria-live="polite"

      className={`
        hidden shrink-0

        items-center gap-1.5

        whitespace-nowrap

        text-[11px]

        sm:inline-flex

        ${
          failed
            ? 'text-rose-600 dark:text-rose-400'
            : 'text-gray-500 dark:text-gray-400'
        }
      `}
    >

      <span
        className={`
          h-2 w-2 shrink-0

          rounded-full

          ${
            saving
              ? 'animate-pulse bg-amber-400'
              : failed
                ? 'bg-rose-500'
                : 'bg-emerald-400'
          }
        `}
      />

      {
        saving
          ? 'Saving…'
          : failed
            ? 'Save failed'
            : 'Saved'
      }

    </span>
  )
}

// ==================================================
// Main Header
// ==================================================

export function Header({
  project,
  saveStatus,
  editorTools,
}: HeaderProps) {
  const { user, logout } = useAuth()

  const navigate = useNavigate()

  const accountRef =
    useRef<HTMLDivElement>(null)

  const accountButtonRef =
    useRef<HTMLButtonElement>(null)

  const [open, setOpen] =
    useState(false)

  const initials =
    (user?.display_name || 'U')
      .trim()
      .slice(0, 2)
      .toUpperCase() || 'U'

  // ==================================================
  // Close account menu
  // ==================================================

  useEffect(() => {
    if (!open) return

    function handleOutsideClick(
      event: PointerEvent,
    ) {
      if (
        event.target instanceof Node &&
        !accountRef.current?.contains(
          event.target,
        )
      ) {
        setOpen(false)
      }
    }

    function handleKeyDown(
      event: KeyboardEvent,
    ) {
      if (event.key === 'Escape') {
        setOpen(false)

        accountButtonRef.current?.focus()
      }
    }

    document.addEventListener(
      'pointerdown',
      handleOutsideClick,
    )

    document.addEventListener(
      'keydown',
      handleKeyDown,
    )

    return () => {
      document.removeEventListener(
        'pointerdown',
        handleOutsideClick,
      )

      document.removeEventListener(
        'keydown',
        handleKeyDown,
      )
    }
  }, [open])

  // ==================================================
  // Logout
  // ==================================================

  async function handleLogout() {
    setOpen(false)

    await logout()

    navigate('/login')
  }

  // ==================================================
  // Render
  // ==================================================

  return (
    <header
      className="
        cl-app-header

        relative z-[90]

        flex h-[56px] w-full min-w-0

        shrink-0 items-center

        gap-2 lg:gap-3

        border-b border-gray-300/40
        dark:border-white/[0.07]

        bg-[#f8fafc]/90
        dark:bg-[#191a20]/90

        px-2.5 lg:px-4

        text-gray-900
        dark:text-gray-100

        backdrop-blur-xl
        backdrop-saturate-150
      "
    >

      {/* ==========================================
          LOGO
      ========================================== */}

      <div
        className="
          cl-header-brand

          flex shrink-0 items-center
        "
      >
        <Logo compact/>
      </div>

      <HeaderSeparator className="hidden lg:block"/>

      {/* ==========================================
          NAVIGATION
      ========================================== */}

      <nav
        aria-label="Workspace navigation"

        className="
          hidden shrink-0 items-center

          gap-0.5

          lg:flex
        "
      >

        {/* Projects */}

        <Link
          to="/dashboard"

          title="Projects"

          aria-label="Projects"

          className={iconButton}
        >
          <FolderOpen
            size={19}
            strokeWidth={1.8}
          />
        </Link>

        {/* AI Studio */}

        {project && (
          <Link
            to={`/projects/${project.id}/ai-studio`}

            title="AI Studio"

            aria-label="AI Studio"

            className={iconButton}
          >
            <WandSparkles
              size={19}
              strokeWidth={1.8}
            />
          </Link>
        )}

      </nav>

      <HeaderSeparator className="hidden lg:block"/>

      {/* ==========================================
          WORKSPACE TITLE
      ========================================== */}

      {!editorTools && (
        <div
          className="
            mx-auto hidden min-w-0

            flex-1 items-center justify-center

            gap-1.5

            text-[12px]

            lg:flex
          "
        >

          <span
            className="
              shrink-0

              text-gray-400
              dark:text-gray-500
            "
          >
            Projects
          </span>

          <span
            className="
              text-gray-300
              dark:text-gray-600
            "
          >
            /
          </span>

          <strong
            title={
              project?.name ||
              'Your workspace'
            }

            className="
              max-w-[240px] truncate

              font-medium

              text-gray-700
              dark:text-gray-200
            "
          >
            {
              project?.name ||
              'Your workspace'
            }
          </strong>

          {project && (
            <ChevronDown
              size={13}
              strokeWidth={1.8}

              className="
                shrink-0

                text-gray-400
                dark:text-gray-500
              "
            />
          )}

        </div>
      )}

      {/* ==========================================
          EDITOR TOOLBAR
      ========================================== */}

      {editorTools && (
        <div
          className="
            cl-header-editor-tools

            flex min-w-0 flex-1

            items-center
          "
        >
          {editorTools}
        </div>
      )}

      {/* ==========================================
          RIGHT ACTIONS
      ========================================== */}

      <div
        className="
          ml-auto flex shrink-0

          items-center gap-2 lg:gap-3
        "
      >

        {/* Save indicator */}

        {saveStatus && (
          <>
            <HeaderSeparator
              className="hidden sm:block"
            />

            <SaveIndicator
              status={saveStatus}
            />
          </>
        )}

        {/* Theme */}

        <HeaderSeparator/>

        <div
          className="
            cl-header-theme

            flex h-9 w-9 shrink-0

            items-center justify-center
          "
        >
          <ThemeToggle compact/>
        </div>

        <HeaderSeparator/>

        {/* ======================================
            ACCOUNT
        ====================================== */}

        <div
          ref={accountRef}

          className="relative shrink-0"
        >

          <button
            ref={accountButtonRef}

            type="button"

            title="Account"

            aria-label="Account"

            aria-expanded={open}

            aria-controls="cl-account-menu"

            onClick={() =>
              setOpen(previous => !previous)
            }

            className={`
              flex h-8 w-8 shrink-0

              items-center justify-center

              rounded-full

              border-0

              text-[11px] font-semibold

              transition-colors duration-150

              outline-none

              focus-visible:ring-2
              focus-visible:ring-violet-500/40

              ${
                open
                  ? `
                    bg-violet-500/20

                    text-violet-700
                    dark:text-violet-200
                  `
                  : `
                    bg-violet-500/10

                    text-violet-600
                    dark:text-violet-300

                    hover:bg-violet-500/20
                  `
              }
            `}
          >
            {initials}
          </button>

          {/* ====================================
              ACCOUNT DROPDOWN
          ==================================== */}

          {open && (
            <div
              id="cl-account-menu"

              className="
                absolute right-0 top-full

                z-50 mt-2

                w-56

                overflow-hidden

                rounded-xl

                border border-gray-300/60
                dark:border-white/10

                bg-[#f8fafc]/95
                dark:bg-[#24252c]/95

                p-1.5

                shadow-xl shadow-black/10

                backdrop-blur-xl
              "
            >

              {/* Account information */}

              <div
                className="
                  flex min-w-0 items-center

                  gap-2.5

                  px-2 py-2.5
                "
              >

                <div
                  className="
                    flex h-9 w-9 shrink-0

                    items-center justify-center

                    rounded-full

                    bg-violet-500/10

                    text-xs font-semibold

                    text-violet-600
                    dark:text-violet-300
                  "
                >
                  {initials}
                </div>

                <div className="min-w-0 flex-1">

                  <strong
                    className="
                      block truncate

                      text-xs font-semibold

                      text-gray-800
                      dark:text-gray-100
                    "
                  >
                    {user?.display_name || 'Account'}
                  </strong>

                  <small
                    title={user?.email}

                    className="
                      mt-0.5 block truncate

                      text-[10px]

                      text-gray-500
                      dark:text-gray-400
                    "
                  >
                    {user?.email}
                  </small>

                </div>

              </div>

              <div
                className="
                  my-1 h-px

                  bg-gray-300/50
                  dark:bg-white/[0.07]
                "
              />

              {/* Profile */}

              <Link
                to="/profile"

                onClick={() => setOpen(false)}

                className={menuItem}
              >
                <UserRound
                  size={15}
                  strokeWidth={1.8}
                />

                Profile
              </Link>

              {/* Settings */}

              <Link
                to="/settings"

                onClick={() => setOpen(false)}

                className={menuItem}
              >
                <Settings
                  size={15}
                  strokeWidth={1.8}
                />

                Settings
              </Link>

              <div
                className="
                  my-1 h-px

                  bg-gray-300/50
                  dark:bg-white/[0.07]
                "
              />

              {/* Logout */}

              <button
                type="button"

                onClick={() => void handleLogout()}

                className={`
                  ${menuItem}

                  hover:!bg-rose-500/[0.06]

                  hover:!text-rose-600
                  dark:hover:!text-rose-400
                `}
              >
                <LogOut
                  size={15}
                  strokeWidth={1.8}
                />

                Logout
              </button>

            </div>
          )}

        </div>

      </div>

    </header>
  )
}
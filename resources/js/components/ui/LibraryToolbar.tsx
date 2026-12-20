
import type { ReactNode } from 'react'
import { Search, X } from 'lucide-react'

import {
  SearchFilter,
  type SearchFilterOption,
} from './SearchFilter'

// ==================================================
// Types
// ==================================================

export interface ToolbarAction {
  id: string
  label: string
  icon: ReactNode
  onClick: () => void

  active?: boolean
  accent?: boolean
  disabled?: boolean

  separatorBefore?: boolean
  opensDrawer?: boolean
}

export interface ToolbarFilter<T extends string> {
  value: T
  onChange: (value: T) => void
  options: SearchFilterOption<T>[]
  defaultValue?: T
}

export interface LibraryToolbarProps<T extends string> {
  search?: string
  onSearchChange?: (value: string) => void
  placeholder?: string

  filter?: ToolbarFilter<T>

  count?: number
  countLabel?: string

  actions?: ToolbarAction[]

  sticky?: boolean
  blur?: boolean
  border?: boolean
  disabled?: boolean

  topOffset?: number
  className?: string
}

// ==================================================
// Shared styles
// ==================================================

const actionClass = `
  relative inline-flex
  h-7 w-7 shrink-0
  items-center justify-center

  rounded-md
  border-0
  bg-transparent
  shadow-none

  transition-colors duration-150

  focus-visible:outline
  focus-visible:outline-2
  focus-visible:outline-violet-500

  disabled:cursor-not-allowed
  disabled:opacity-40
`

const inactiveClass = `
  text-gray-500
  dark:text-gray-400

  hover:text-gray-900
  dark:hover:text-white
`

const activeClass = `
  text-violet-600
  dark:text-violet-300

  hover:text-violet-800
  dark:hover:text-violet-200
`

// ==================================================
// Toolbar Separator
// ==================================================

export function ToolbarSeparator() {
  return (
    <span
      aria-hidden="true"
      className="
        mx-0.5 h-4 w-px shrink-0
        bg-gray-400/25
        dark:bg-white/15
      "
    />
  )
}

// ==================================================
// Toolbar Actions
// ==================================================

export function ToolbarActions({
  actions,
  disabled = false,
  className = '',
}: {
  actions: ToolbarAction[]
  disabled?: boolean
  className?: string
}) {
  return (
    <div
      role="group"
      aria-label="Toolbar actions"
      className={`
        flex shrink-0 items-center gap-0.5
        border-0 bg-transparent shadow-none
        ${className}
      `}
    >
      {actions.map(action => (
        <ToolbarActionItem
          key={action.id}
          action={action}
          disabled={disabled}
        />
      ))}
    </div>
  )
}

// ==================================================
// Toolbar Action Item
// ==================================================

function ToolbarActionItem({
  action,
  disabled,
}: {
  action: ToolbarAction
  disabled: boolean
}) {
  return (
    <>
      {action.separatorBefore && (
        <ToolbarSeparator/>
      )}

      <button
        type="button"

        title={action.label}
        aria-label={action.label}

        aria-pressed={
          action.opensDrawer
            ? undefined
            : action.active
        }

        aria-haspopup={
          action.opensDrawer
            ? 'dialog'
            : undefined
        }

        aria-expanded={
          action.opensDrawer
            ? Boolean(action.active)
            : undefined
        }

        disabled={disabled || action.disabled}

        onClick={action.onClick}

        className={`
          ${actionClass}
          ${
            action.active || action.accent
              ? activeClass
              : inactiveClass
          }
        `}
      >
        {action.icon}

        {action.active && (
          <span
            aria-hidden="true"
            className="
              absolute bottom-0
              h-0.5 w-3
              rounded-full
              bg-violet-500
            "
          />
        )}
      </button>
    </>
  )
}

// ==================================================
// Simple transparent search
// ==================================================

function ToolbarSearch({
  search,
  onChange,
  placeholder,
  disabled,
}: {
  search: string
  onChange: (value: string) => void
  placeholder: string
  disabled: boolean
}) {
  return (
    <div
      className="
        flex w-full min-w-0
        items-center gap-2

        border-0
        bg-transparent
        shadow-none

        px-1
      "
    >
      <Search
        size={16}
        className="
          shrink-0
          text-gray-400
          dark:text-gray-500
        "
      />

      <input
        type="search"
        value={search}
        disabled={disabled}

        placeholder={placeholder}
        aria-label={placeholder}

        onChange={event =>
          onChange(event.target.value)
        }

        className="
          h-7 w-0 min-w-0 flex-1

          border-0
          bg-transparent
          shadow-none

          text-xs
          text-gray-900
          dark:text-white

          outline-none

          placeholder:text-gray-400

          disabled:opacity-50

          [&::-webkit-search-cancel-button]:hidden
        "
      />

      {search && (
        <button
          type="button"
          disabled={disabled}

          title="Clear search"
          aria-label="Clear search"

          onClick={() => onChange('')}

          className={`
            ${actionClass}
            ${inactiveClass}
          `}
        >
          <X size={14}/>
        </button>
      )}
    </div>
  )
}

// ==================================================
// Library Toolbar
// ==================================================

export function LibraryToolbar<
  T extends string = string
>({
  search = '',
  onSearchChange,

  placeholder = 'Search...',

  filter,

  count,
  countLabel = 'elements',

  actions = [],

  sticky = true,
  blur = true,
  border = true,

  disabled = false,

  topOffset = 0,
  className = '',
}: LibraryToolbarProps<T>) {
  return (
    <header
      style={
        sticky
          ? { top: topOffset }
          : undefined
      }

      className={`
        ${sticky ? 'sticky z-30' : 'relative'}

        w-full min-w-0 shrink-0
        overflow-visible

        rounded-none
        shadow-none

        ${
          blur
            ? `
              bg-white/85
              dark:bg-[#151b25]/85

              backdrop-blur-2xl
              backdrop-saturate-100
            `
            : 'bg-transparent'
        }

        ${
          border
            ? `
              border-b border-gray-300/30
              dark:border-white/[0.07]
            `
            : 'border-0'
        }

        px-2 py-1.5

        ${className}
      `}
    >
      <div
        className="
          flex w-full min-w-0
          flex-nowrap items-center
          gap-1
        "
      >

        {/* Search and optional category filter */}

        {onSearchChange && (
          <div className="min-w-0 flex-1">
            {filter ? (
              <SearchFilter<T>
                search={search}
                onSearchChange={onSearchChange}

                filter={filter.value}
                onFilterChange={filter.onChange}

                options={filter.options}
                defaultFilter={filter.defaultValue}

                placeholder={placeholder}
                disabled={disabled}

                variant="ghost"
              />
            ) : (
              <ToolbarSearch
                search={search}
                onChange={onSearchChange}
                placeholder={placeholder}
                disabled={disabled}
              />
            )}
          </div>
        )}

        {/* Counter */}

        {count !== undefined && (
          <span
            title={`${count} ${countLabel}`}
            aria-label={`${count} ${countLabel}`}
            className="
              shrink-0
              border-0
              bg-transparent
              shadow-none

              px-1

              text-[10px]
              font-medium
              tabular-nums

              text-gray-500
              dark:text-gray-400
            "
          >
            {count}
          </span>
        )}

        {/* Actions */}

        {actions.length > 0 && (
          <>
            {(onSearchChange || count !== undefined) && (
              <ToolbarSeparator/>
            )}

            <ToolbarActions
              actions={actions}
              disabled={disabled}
            />
          </>
        )}

      </div>
    </header>
  )
}

export default LibraryToolbar

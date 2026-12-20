
import { useEffect, useId, useRef, useState } from 'react'
import type { ReactNode } from 'react'

import {
  Search,
  SlidersHorizontal,
  ChevronDown,
  Check,
  X,
} from 'lucide-react'

export interface SearchFilterOption<T extends string> {
  value: T
  label: string
  icon?: ReactNode
}

interface SearchFilterProps<T extends string> {
  search: string
  onSearchChange: (value: string) => void

  filter: T
  onFilterChange: (value: T) => void

  options: SearchFilterOption<T>[]

  placeholder?: string
  defaultFilter?: T
  disabled?: boolean
  className?: string

  variant?: 'default' | 'ghost'
}

export function SearchFilter<T extends string>({
  search,
  onSearchChange,

  filter,
  onFilterChange,

  options,

  placeholder = 'Search...',
  defaultFilter,
  disabled = false,
  className = '',

  variant = 'default',
}: SearchFilterProps<T>) {
  const [open, setOpen] = useState(false)

  const containerRef = useRef<HTMLDivElement>(null)
  const triggerRef = useRef<HTMLButtonElement>(null)

  const menuId = useId()

  const isGhost = variant === 'ghost'

  const selected = options.find(
    option => option.value === filter,
  )

  const isFiltered =
    filter !== (defaultFilter ?? options[0]?.value)

  useEffect(() => {
    if (!open) return

    const handleOutside = (event: PointerEvent) => {
      if (
        containerRef.current &&
        !containerRef.current.contains(event.target as Node)
      ) {
        setOpen(false)
      }
    }

    const handleKeyDown = (event: KeyboardEvent) => {
      if (event.key === 'Escape') {
        event.preventDefault()
        setOpen(false)
        triggerRef.current?.focus()
      }
    }

    document.addEventListener('pointerdown', handleOutside)
    document.addEventListener('keydown', handleKeyDown)

    return () => {
      document.removeEventListener(
        'pointerdown',
        handleOutside,
      )

      document.removeEventListener(
        'keydown',
        handleKeyDown,
      )
    }
  }, [open])

  useEffect(() => {
    if (disabled) setOpen(false)
  }, [disabled])

  return (
    <div
      ref={containerRef}
      className={`relative w-full min-w-0 ${className}`}
    >
      {/* Search bar */}

      <div
        className={`
          flex w-full min-w-0
          items-center gap-2
          transition-colors

          ${
            isGhost
              ? `
                border-0
                bg-transparent
                shadow-none
                px-1 py-0
              `
              : `
                rounded-xl
                border border-gray-200
                dark:border-white/10

                bg-gray-50/90
                dark:bg-white/[0.035]

                px-3 py-1.5

                focus-within:border-violet-500/70
              `
          }
        `}
      >
        <Search
          size={16}
          className="shrink-0 text-gray-400"
        />

        <input
          type="search"
          value={search}
          disabled={disabled}
          onChange={event =>
            onSearchChange(event.target.value)
          }
          placeholder={placeholder}
          aria-label={placeholder}
          className={`
            w-0 min-w-0 flex-1

            border-0
            bg-transparent
            shadow-none

            text-xs
            text-gray-900
            dark:text-white

            placeholder:text-gray-400

            outline-none
            disabled:opacity-50

            [&::-webkit-search-cancel-button]:hidden

            ${isGhost ? 'h-7' : 'h-8'}
          `}
        />

        {/* Clear search */}

        {search && (
          <button
            type="button"
            disabled={disabled}
            onClick={() => onSearchChange('')}
            title="Clear search"
            aria-label="Clear search"
            className={`
              flex h-6 w-6 shrink-0
              items-center justify-center

              rounded-md
              text-gray-400

              transition-colors

              ${
                isGhost
                  ? `
                    bg-transparent
                    hover:text-gray-900
                    dark:hover:text-white
                  `
                  : `
                    hover:bg-gray-200
                    dark:hover:bg-white/10
                  `
              }
            `}
          >
            <X size={13}/>
          </button>
        )}

        {/* Separator */}

        <span
          aria-hidden="true"
          className="
            h-4 w-px shrink-0

            bg-gray-400/25
            dark:bg-white/15
          "
        />

        {/* Filter trigger */}

        <button
          ref={triggerRef}
          type="button"
          disabled={disabled}
          aria-expanded={open && !disabled}
          aria-controls={menuId}
          aria-label="Filter components"
          title={`Filter: ${selected?.label ?? 'All'}`}
          onClick={() => setOpen(previous => !previous)}
          className={`
            relative flex shrink-0
            items-center justify-center gap-1.5

            rounded-lg px-2

            text-[11px] font-medium

            transition-colors
            disabled:opacity-50

            ${isGhost ? 'h-7' : 'h-8'}

            ${
              isGhost
                ? `
                  bg-transparent
                  ${
                    open || isFiltered
                      ? 'text-violet-600 dark:text-violet-300'
                      : `
                        text-gray-500 dark:text-gray-400
                        hover:text-gray-900
                        dark:hover:text-white
                      `
                  }
                `
                : open || isFiltered
                  ? `
                    bg-violet-100 text-violet-700
                    dark:bg-violet-500/15
                    dark:text-violet-300
                  `
                  : `
                    text-gray-500 dark:text-gray-400
                    hover:bg-gray-200/70
                    dark:hover:bg-white/10
                  `
            }
          `}
        >
          <SlidersHorizontal size={15}/>

          <span className="max-w-[85px] truncate">
            {selected?.label ?? 'Filter'}
          </span>

          <ChevronDown
            size={12}
            className={`
              transition-transform duration-200
              ${open ? 'rotate-180' : ''}
            `}
          />

          {isFiltered && (
            <span
              className="
                absolute right-0 top-0
                h-1.5 w-1.5
                rounded-full
                bg-violet-500
              "
            />
          )}
        </button>
      </div>

      {/* Filter dropdown */}

      {open && !disabled && (
        <div
          id={menuId}
          role="group"
          aria-label="Filter by category"
          className="
            absolute right-0 top-full z-50

            mt-2 w-48 max-w-full

            overflow-hidden
            rounded-xl

            border border-gray-200/80
            dark:border-white/10

            bg-white/95
            dark:bg-[#1b2230]/95

            backdrop-blur-xl
            shadow-xl

            p-1.5
          "
        >
          <div
            className="
              px-2.5 pb-2 pt-1.5

              text-[10px] font-semibold
              uppercase tracking-wider

              text-gray-400
            "
          >
            Filter by category
          </div>

          {options.map(option => {
            const active = filter === option.value

            return (
              <button
                key={option.value}
                type="button"
                aria-pressed={active}
                onClick={() => {
                  onFilterChange(option.value)
                  setOpen(false)
                  triggerRef.current?.focus()
                }}
                className={`
                  flex w-full min-w-0
                  items-center gap-2.5

                  rounded-lg
                  px-2.5 py-2.5

                  text-left text-xs

                  transition-colors

                  ${
                    active
                      ? `
                        bg-violet-100
                        text-violet-700

                        dark:bg-violet-500/15
                        dark:text-violet-300
                      `
                      : `
                        text-gray-600
                        dark:text-gray-300

                        hover:bg-gray-100
                        dark:hover:bg-white/[0.06]
                      `
                  }
                `}
              >
                {option.icon && (
                  <span className="flex shrink-0 items-center">
                    {option.icon}
                  </span>
                )}

                <span className="min-w-0 flex-1 truncate">
                  {option.label}
                </span>

                {active && (
                  <Check size={14} className="shrink-0"/>
                )}
              </button>
            )
          })}
        </div>
      )}
    </div>
  )
}

export default SearchFilter

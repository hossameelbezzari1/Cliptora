
import { useMemo, useState } from 'react'

import {
  Braces,
  Check,
  Clock3,
  Copy,
  Database,
  Edit3,
  Hash,
  Palette,
  RefreshCw,
  Trash2,
  Type,
  Variable,
  Plus,
  Search,
} from 'lucide-react'

import { api } from '../../../lib/api'

import type {
  SmartLibraryModel,
  LibraryItem,
} from './useSmartLibrary'

import type { VariableType } from '../../../lib/variables'

// ==================================================
// Helpers
// ==================================================

function getString(value: unknown): string {
  if (value === null || value === undefined) {
    return ''
  }

  if (typeof value === 'object') {
    return JSON.stringify(value)
  }

  return String(value)
}

const iconFor = (type: string) =>
  type === 'number' || type === 'percentage'
    ? Hash
    : type === 'color'
      ? Palette
      : type === 'boolean'
        ? Variable
        : type === 'date' ||
          type === 'datetime' ||
          type === 'duration'
          ? Clock3
          : type === 'json'
            ? Braces
            : Type

const actionButton = `
  inline-flex h-6 w-6 shrink-0
  items-center justify-center
  rounded-md border-0
  bg-transparent shadow-none
  transition-colors
  disabled:opacity-40
  focus-visible:outline
  focus-visible:outline-violet-500
`

const neutralAction = `
  text-gray-500 dark:text-gray-400
  hover:text-violet-600
  dark:hover:text-violet-300
`

// ==================================================
// Saved Variables
// ==================================================

export function SavedVariablesTab({
  library,
  search,
  onTest,
  onEditCopy,
  compact = false,
}: {
  library: SmartLibraryModel
  search: string
  onTest: (name: string) => void
  onEditCopy?: () => void
  compact?: boolean
}) {
  const [copied, setCopied] = useState('')

  const [duplicating, setDuplicating] =
    useState<number | null>(null)

  const {
    all,
    busy,
    refresh,
    remove,
    setName,
    setValue,
    setVarType,
    setError,
  } = library

  // Saved variables and search

  const saved = useMemo(() => {
    const query = search.trim().toLowerCase()

    return all
      .filter(item => item.kind === 'variable')
      .filter(item =>
        `
          ${item.name}
          ${getString(item.payload.value)}
          ${getString(item.payload.type)}
        `.toLowerCase().includes(query),
      )
      .sort((a, b) => b.id - a.id)
  }, [all, search])

  const total = all.filter(
    item => item.kind === 'variable',
  ).length

  // ==================================================
  // Generate unique names
  // ==================================================

  const uniqueCopyName = (base: string) => {
    const taken = new Set(
      all
        .filter(item => item.kind === 'variable')
        .map(item => item.name.toLowerCase()),
    )

    let candidate = `${base}_copy`
    let index = 2

    while (taken.has(candidate.toLowerCase())) {
      candidate = `${base}_copy_${index}`
      index += 1
    }

    return candidate
  }

  // ==================================================
  // Edit as a new copy
  // ==================================================

  const editCopy = (item: LibraryItem) => {
    setName(uniqueCopyName(item.name))

    setVarType(
      (item.payload.type ?? 'string') as VariableType,
    )

    setValue(getString(item.payload.value))

    onEditCopy?.()

    requestAnimationFrame(() => {
      document
        .getElementById('cl-new-variable-name')
        ?.focus()
    })
  }

  // ==================================================
  // Duplicate variable
  // ==================================================

  const duplicate = async (item: LibraryItem) => {
    if (duplicating !== null || busy) return

    setDuplicating(item.id)

    try {
      await api('/library', {
        method: 'POST',
        body: JSON.stringify({
          kind: 'variable',
          name: uniqueCopyName(item.name),
          parent_id: item.parent_id,
          payload: { ...item.payload },
        }),
      })

      await refresh()
    } catch (exc) {
      setError(
        exc instanceof Error
          ? exc.message
          : 'Could not duplicate variable',
      )
    } finally {
      setDuplicating(null)
    }
  }

  // ==================================================
  // Copy reference
  // ==================================================

  const copy = async (name: string) => {
    const reference = `{{${name}}}`

    try {
      await navigator.clipboard.writeText(reference)
      setCopied(name)
    } catch {
      setError('Could not copy variable reference.')
    }
  }

  // ==================================================
  // Render
  // ==================================================

  return (
    <section
      className={`
        min-w-0 w-full
        ${
          compact
            ? 'bg-transparent'
            : `
              rounded-xl border border-gray-200
              dark:border-white/10 p-3
            `
        }
      `}
    >

      {/* Compact section header */}

      <header
        className="
          flex min-w-0 items-center gap-2
          border-b border-gray-200/80
          dark:border-white/[0.07]
          px-2 py-2.5
        "
      >
        <Database
          size={15}
          className="shrink-0 text-violet-600 dark:text-violet-400"
        />

        <h3
          className="
            min-w-0 flex-1 truncate
            text-[11px] font-semibold
            text-gray-700 dark:text-gray-200
          "
        >
          Custom Variables
        </h3>

        <span
          title={`${total} saved variables`}
          className="
            shrink-0
            text-[10px] tabular-nums
            text-gray-500 dark:text-gray-400
          "
        >
          {saved.length}
        </span>

        {!compact && (
          <button
            type="button"
            title="Refresh saved variables"
            aria-label="Refresh saved variables"
            onClick={() => void refresh()}
            className={`${actionButton} ${neutralAction}`}
          >
            <RefreshCw size={13}/>
          </button>
        )}
      </header>

      {/* Saved variable rows */}

      <div
        className="
          min-w-0
          divide-y divide-gray-200/80
          dark:divide-white/[0.07]
        "
      >

        {saved.map(item => {
          const type = getString(
            item.payload.type || 'string',
          )

          const Icon = iconFor(type)

          const rawValue = getString(item.payload.value)

          const displayed = type === 'boolean'
            ? (
                item.payload.value === true ||
                item.payload.value === 'true'
                  ? 'true'
                  : 'false'
              )
            : rawValue || '\u2014'

          return (
            <div
              key={item.id}
              className="
                flex w-full min-w-0
                items-center gap-1.5

                bg-transparent
                px-2 py-2.5

                hover:bg-gray-500/[0.035]
                dark:hover:bg-white/[0.035]
              "
            >

              {/* Type icon */}

              <Icon
                size={15}
                className="
                  shrink-0
                  text-violet-600
                  dark:text-violet-400
                "
              />

              {/* Name and type */}

              <button
                type="button"
                onClick={() => onTest(item.name)}
                title={`Test {{${item.name}}}`}
                className="
                  min-w-0 flex-[1.4]
                  bg-transparent text-left
                "
              >
                <span
                  className="
                    block truncate
                    font-mono text-[11px]
                    font-medium
                    text-gray-700
                    dark:text-gray-200
                    hover:text-violet-600
                    dark:hover:text-violet-300
                  "
                >
                  {item.name}
                </span>

                <span
                  className="
                    mt-0.5 block truncate
                    capitalize text-[10px]
                    text-gray-500
                    dark:text-gray-400
                  "
                >
                  {type}
                </span>
              </button>

              {/* Value */}

              <span
                title={displayed}
                className="
                  min-w-0 flex-1 truncate
                  text-right text-[11px]
                  text-gray-600
                  dark:text-gray-300
                "
              >
                {displayed}
              </span>

              {/* Edit as a copy */}

              <button
                type="button"
                title="Edit as a new copy"
                aria-label={`Edit a copy of ${item.name}`}
                onClick={() => editCopy(item)}
                className={`${actionButton} ${neutralAction}`}
              >
                <Edit3 size={13}/>
              </button>

              {/* Duplicate */}

              <button
                type="button"
                disabled={busy || duplicating !== null}
                title={
                  duplicating === item.id
                    ? 'Duplicating...'
                    : 'Duplicate variable'
                }
                aria-label={`Duplicate ${item.name}`}
                onClick={() => void duplicate(item)}
                className={`${actionButton} ${neutralAction}`}
              >
                {duplicating === item.id
                  ? <RefreshCw size={13} className="animate-spin"/>
                  : <Copy size={13}/>
                }
              </button>

              {/* Copy reference */}

              <button
                type="button"
                title="Copy variable reference"
                aria-label={`Copy reference for ${item.name}`}
                onClick={() => void copy(item.name)}
                className={`
                  ${actionButton}
                  ${
                    copied === item.name
                      ? 'text-emerald-600 dark:text-emerald-400'
                      : neutralAction
                  }
                `}
              >
                {copied === item.name
                  ? <Check size={13}/>
                  : <Braces size={13}/>
                }
              </button>

              {/* Test variable */}

              <button
                type="button"
                title="Use in expression tester"
                aria-label={`Use ${item.name}`}
                onClick={() => onTest(item.name)}
                className={`
                  ${actionButton}
                  text-violet-600
                  dark:text-violet-400
                `}
              >
                <Plus size={14}/>
              </button>

              {/* Delete */}

              <button
                type="button"
                disabled={busy}
                title="Delete variable"
                aria-label={`Delete ${item.name}`}
                onClick={() => void remove(item)}
                className={`
                  ${actionButton}
                  text-gray-400
                  hover:text-rose-600
                  dark:hover:text-rose-400
                `}
              >
                <Trash2 size={13}/>
              </button>

            </div>
          )
        })}

      </div>

      {/* Empty state */}

      {saved.length === 0 && (
        <div
          className="
            flex flex-col items-center
            justify-center gap-2
            px-3 py-8 text-center
          "
        >
          {search
            ? <Search size={24} className="text-gray-400"/>
            : <Variable size={24} className="text-gray-400"/>
          }

          <span className="text-xs text-gray-600 dark:text-gray-300">
            {search
              ? 'No matching saved variables'
              : 'No custom variables yet'
            }
          </span>

          {!search && onEditCopy && (
            <button
              type="button"
              onClick={onEditCopy}
              className="
                inline-flex items-center gap-1.5
                bg-transparent
                text-[11px] font-medium
                text-violet-600
                dark:text-violet-400
              "
            >
              <Plus size={14}/>
              Create Variable
            </button>
          )}

        </div>
      )}

    </section>
  )
}

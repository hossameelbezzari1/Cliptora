
import { useMemo, useState } from 'react'

import {
  Braces,
  CalendarDays,
  Check,
  Clock3,
  Copy,
  FileImage,
  FolderOpen,
  Info,
  Layers3,
  MonitorPlay,
  Variable,
  Plus,
  Search,
} from 'lucide-react'

import { interpolateVariables } from '../../../lib/variables'
import type { SmartLibraryModel } from './useSmartLibrary'

// ==================================================
// Types
// ==================================================

export type VariableFilter =
  | 'All'
  | 'Project'
  | 'Media'
  | 'Date/Time'
  | 'System'
  | 'Custom'

type BuiltInCategory = Exclude<
  VariableFilter,
  'All' | 'Custom'
>

type BuiltIn = {
  key: string
  label: string
  description: string
  category: BuiltInCategory
  icon: typeof Variable
}

// ==================================================
// Built-in variables
// ==================================================

export const defaultVariables: BuiltIn[] = [
  {
    key: 'project.title',
    label: 'Project title',
    description: 'Project title',
    category: 'Project',
    icon: FolderOpen,
  },
  {
    key: 'project.description',
    label: 'Project description',
    description: 'Project description',
    category: 'Project',
    icon: FolderOpen,
  },
  {
    key: 'project.width',
    label: 'Project width',
    description: 'Canvas width (px)',
    category: 'Project',
    icon: MonitorPlay,
  },
  {
    key: 'project.height',
    label: 'Project height',
    description: 'Canvas height (px)',
    category: 'Project',
    icon: MonitorPlay,
  },
  {
    key: 'project.resolution',
    label: 'Resolution',
    description: 'Canvas resolution',
    category: 'Project',
    icon: MonitorPlay,
  },
  {
    key: 'project.fps',
    label: 'Frame rate',
    description: 'Frames per second',
    category: 'Project',
    icon: Clock3,
  },
  {
    key: 'project.duration',
    label: 'Project duration',
    description: 'Timeline duration (s)',
    category: 'Project',
    icon: Clock3,
  },
  {
    key: 'project.created_at',
    label: 'Created at',
    description: 'Project creation date',
    category: 'Project',
    icon: CalendarDays,
  },
  {
    key: 'project.updated_at',
    label: 'Updated at',
    description: 'Project last update',
    category: 'Project',
    icon: CalendarDays,
  },
  {
    key: 'project.clips_count',
    label: 'Clips count',
    description: 'Number of clips',
    category: 'Project',
    icon: Layers3,
  },
  {
    key: 'project.layers_count',
    label: 'Layers count',
    description: 'Number of layers',
    category: 'Project',
    icon: Layers3,
  },
  {
    key: 'media.file_name',
    label: 'Media filename',
    description: 'Current media file name',
    category: 'Media',
    icon: FileImage,
  },
  {
    key: 'media.extension',
    label: 'Media extension',
    description: 'Current media extension',
    category: 'Media',
    icon: FileImage,
  },
  {
    key: 'now()',
    label: 'Current date & time',
    description: 'Current date/time function',
    category: 'Date/Time',
    icon: Clock3,
  },
  {
    key: 'today()',
    label: 'Today',
    description: 'Current calendar date',
    category: 'Date/Time',
    icon: CalendarDays,
  },
  {
    key: 'now() + 1h',
    label: 'One hour later',
    description: 'Date plus one hour',
    category: 'Date/Time',
    icon: Clock3,
  },
  {
    key: 'system.now',
    label: 'System timestamp',
    description: 'Timestamp from editor context',
    category: 'System',
    icon: Braces,
  },
]

// ==================================================
// Shared styles
// ==================================================

const categoryTheme: Record<BuiltInCategory, string> = {
  Project: 'text-sky-600 dark:text-sky-400',
  Media: 'text-teal-600 dark:text-teal-400',
  'Date/Time': 'text-violet-600 dark:text-violet-400',
  System: 'text-amber-600 dark:text-amber-400',
}

const actionButton = `
  inline-flex h-7 w-7 shrink-0
  items-center justify-center
  rounded-md
  border-0 bg-transparent shadow-none
  transition-colors
  focus-visible:outline
  focus-visible:outline-violet-500
`

// ==================================================
// Helpers
// ==================================================

function toDisplay(raw: unknown): string {
  if (
    raw === undefined ||
    raw === null ||
    raw === ''
  ) {
    return 'Not set'
  }

  if (typeof raw === 'object') {
    return JSON.stringify(raw)
  }

  return String(raw)
}

export function filterDefaultVariables(
  search: string,
  category: VariableFilter,
) {
  const query = search.trim().toLowerCase()

  return defaultVariables.filter(item => {
    if (
      category !== 'All' &&
      item.category !== category
    ) {
      return false
    }

    return `
      ${item.key}
      ${item.label}
      ${item.description}
    `.toLowerCase().includes(query)
  })
}

// ==================================================
// Default Variables
// ==================================================

export function DefaultVariablesTab({
  library,
  search,
  category,
  onUse,
}: {
  library: SmartLibraryModel
  search: string
  category: VariableFilter
  onUse: (reference: string) => void
}) {
  const [copied, setCopied] = useState('')

  const visible = useMemo(
    () => filterDefaultVariables(search, category),
    [search, category],
  )

  const copy = async (reference: string) => {
    try {
      await navigator.clipboard.writeText(reference)
      setCopied(reference)
    } catch {
      library.setError('Could not copy variable reference.')
    }
  }

  return (
    <section className="min-w-0 w-full">

      {/* Variables list */}

      <div
        className="
          min-w-0
          divide-y divide-gray-200/80
          dark:divide-white/[0.07]
        "
      >
        {visible.map(item => {
          const reference = `{{${item.key}}}`

          let rendered: unknown

          try {
            rendered = item.key.includes('(')
              ? interpolateVariables(
                  reference,
                  library.vars,
                  library.context,
                )
              : library.context[
                  item.key as keyof typeof library.context
                ]
          } catch {
            rendered = 'Unavailable'
          }

          const preview = toDisplay(rendered)
          const Icon = item.icon

          const isCopied = copied === reference

          return (
            <div
              key={item.key}
              className="
                group
                flex w-full min-w-0
                items-center gap-2

                bg-transparent

                px-2 py-2.5

                transition-colors
                hover:bg-gray-500/[0.035]
                dark:hover:bg-white/[0.035]
              "
            >

              {/* Category icon */}

              <Icon
                size={16}
                className={`
                  shrink-0
                  ${categoryTheme[item.category]}
                `}
              />

              {/* Variable information */}

              <div className="min-w-0 flex-[1.4]">

                <div
                  title={reference}
                  className="
                    truncate
                    font-mono text-[11px]
                    font-medium
                    text-gray-700
                    dark:text-gray-200
                  "
                >
                  {item.key}
                </div>

                <div
                  title={item.description}
                  className="
                    mt-0.5 truncate
                    text-[10px]
                    text-gray-500
                    dark:text-gray-400
                  "
                >
                  {item.description}
                </div>

              </div>

              {/* Read-only value */}

              <span
                title={preview}
                className="
                  min-w-0 flex-1
                  truncate text-right
                  text-[11px]
                  tabular-nums
                  text-gray-600
                  dark:text-gray-300
                "
              >
                {preview}
              </span>

              {/* Copy reference */}

              <button
                type="button"
                title={`Copy ${reference}`}
                aria-label={`Copy ${reference}`}
                onClick={() => void copy(reference)}
                className={`
                  ${actionButton}
                  ${
                    isCopied
                      ? 'text-emerald-600 dark:text-emerald-400'
                      : `
                        text-gray-500
                        dark:text-gray-400
                        hover:text-gray-900
                        dark:hover:text-white
                      `
                  }
                `}
              >
                {isCopied
                  ? <Check size={14}/>
                  : <Copy size={14}/>
                }
              </button>

              {/* Use in expression tester */}

              <button
                type="button"
                title={`Use ${reference} in expression`}
                aria-label={`Use ${reference}`}
                onClick={() => onUse(reference)}
                className={`
                  ${actionButton}
                  text-violet-600
                  dark:text-violet-400
                  hover:text-violet-800
                  dark:hover:text-violet-200
                `}
              >
                <Plus size={16}/>
              </button>

            </div>
          )
        })}
      </div>

      {/* Empty state */}

      {visible.length === 0 && (
        <div
          className="
            flex flex-col items-center
            justify-center gap-2
            px-3 py-10 text-center
          "
        >
          <Search size={24} className="text-gray-400"/>

          <span className="text-xs text-gray-600 dark:text-gray-300">
            No matching variables
          </span>

          <span className="text-[10px] text-gray-500 dark:text-gray-400">
            Try another search or category.
          </span>
        </div>
      )}

      {/* Read-only information */}

      {visible.length > 0 && (
        <div
          className="
            flex items-start gap-2
            border-t border-gray-200/80
            dark:border-white/[0.07]
            px-2 py-3
            text-[10px] leading-4
            text-gray-500
            dark:text-gray-400
          "
        >
          <Info size={13} className="mt-0.5 shrink-0"/>

          <p>
            Built-in variables are read-only.
            Values come from the current editor context.
            Some fields may be unavailable until project
            or media metadata is loaded.
          </p>
        </div>
      )}

    </section>
  )
}

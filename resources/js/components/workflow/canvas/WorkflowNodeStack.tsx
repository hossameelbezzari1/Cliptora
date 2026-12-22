
import {
  useMemo,
  useState,
  type ReactNode,
} from 'react'

import {
  AudioLines,
  ChevronDown,
  ChevronRight,
  Film,
  Layers3,
  ListTree,
} from 'lucide-react'

type JsonObject = Record<string, unknown>

export type WorkflowStackInfo = {
  settings: Record<string, unknown>
  result?: unknown
  nodeType: string
}

type StackMode =
  | 'single'
  | 'item'
  | 'items'
  | 'element'
  | 'elements'
  | 'loop'
  | 'batch'
  | 'fetch'
  | 'groups'

type StackEntry = {
  id: string
  label: string
  title: string
  clips: {
    id: string
    label: string
    duration: number | null
  }[]
  audio: {
    filename: string
    duration: number | null
  } | null
  status: string
  detailsAvailable: boolean
}

type StackView = {
  mode: StackMode
  count: number | null
  entries: StackEntry[]
  hasMore: boolean
  isSummary: boolean
}

const MAX_DISPLAY = 100

function objectOf(value: unknown): JsonObject {
  return value !== null &&
    typeof value === 'object' &&
    !Array.isArray(value)
    ? value as JsonObject
    : {}
}

function stringOf(value: unknown): string {
  return typeof value === 'string' ? value : ''
}

function countOf(value: unknown): number | null {
  return typeof value === 'number' &&
    Number.isFinite(value) &&
    value >= 0
    ? Math.floor(value)
    : null
}

function secondsOf(value: unknown): number | null {
  return typeof value === 'number' &&
    Number.isFinite(value) &&
    value >= 0
    ? value
    : null
}

function formatSeconds(value: number | null): string {
  if (value === null) return ''

  const minutes = Math.floor(value / 60)
  const seconds = Math.floor(value % 60)

  return [
    String(minutes).padStart(2, '0'),
    String(seconds).padStart(2, '0'),
  ].join(':')
}

function letterOf(index: number): string {
  let number = index
  let output = ''

  do {
    output = String.fromCharCode(
      65 + (number % 26)
    ) + output

    number = Math.floor(number / 26) - 1
  } while (number >= 0)

  return output
}

function modeOf(info: WorkflowStackInfo): StackMode {
  const cfg = info.settings

  const execution = stringOf(
    cfg.execution_mode ?? 'once'
  ).toLowerCase()

  const shape = stringOf(
    cfg.execution_input_shape
  ).toLowerCase()

  const nodeType = info.nodeType.toLowerCase()

  if (execution === 'batch') return 'batch'

  if (
    execution === 'loop' ||
    nodeType.startsWith('items.loop') ||
    nodeType.startsWith('items.repeat_until') ||
    nodeType.startsWith('flow.loop')
  ) {
    return 'loop'
  }

  if (
    execution === 'for_each' ||
    execution === 'per_item'
  ) {
    return shape === 'element' ||
      shape === 'elements'
      ? 'elements'
      : 'items'
  }

  if (
    execution === 'fetch' ||
    nodeType.includes('fetch')
  ) {
    return 'fetch'
  }

  if (shape === 'elements') return 'elements'
  if (shape === 'element') return 'element'
  if (shape === 'items') return 'items'

  if (shape === 'item' && execution !== 'once') {
    return 'item'
  }

  return 'single'
}

function collectionCount(
  result: JsonObject,
  paths: string[],
): number | null {
  const collections = result.collections

  if (!Array.isArray(collections)) {
    return null
  }

  for (const path of paths) {
    const found = collections.find(candidate =>
      objectOf(candidate).path === path
    )

    if (found) {
      const count = countOf(
        objectOf(found).elements
      )

      if (count !== null) {
        return count
      }
    }
  }

  return null
}

function makeGroupEntries(
  groups: unknown[],
): StackEntry[] {
  return groups
    .slice(0, MAX_DISPLAY)
    .map((item, index) => {
      const group = objectOf(item)

      const groupId =
        stringOf(group.group_id) ||
        `group_${String(index + 1).padStart(4, '0')}`

      const clips = Array.isArray(group.clips)
        ? group.clips.map((item, clipIndex) => {
            const clip = objectOf(item)

            const start = secondsOf(
              clip.source_start
            )

            const end = secondsOf(
              clip.source_end
            )

            return {
              id:
                stringOf(clip.instance_id) ||
                stringOf(clip.clip_id) ||
                `${groupId}_clip_${clipIndex + 1}`,

              label:
                stringOf(clip.label) ||
                `Clip ${clipIndex + 1}`,

              duration:
                secondsOf(clip.duration) ??
                (
                  start !== null && end !== null
                    ? Math.max(0, end - start)
                    : null
                ),
            }
          })
        : []

      const voice = objectOf(group.voiceover)

      const audioName =
        stringOf(voice.filename) ||
        stringOf(voice.path)

      return {
        id: groupId,
        label:
          stringOf(group.label) ||
          letterOf(index),

        title:
          stringOf(group.title) ||
          `Group ${index + 1}`,

        clips,

        audio: audioName
          ? {
              filename:
                audioName.split(/[\\/]/).pop() ||
                audioName,

              duration: secondsOf(
                voice.duration
              ),
            }
          : null,

        status:
          stringOf(group.status) ||
          'completed',

        detailsAvailable: true,
      }
    })
}

function makeItemEntries(
  items: unknown[],
): StackEntry[] {
  return items
    .slice(0, MAX_DISPLAY)
    .map((item, index) => {
      const wrapper = objectOf(item)

      const data =
        wrapper.__cliptora_item === true
          ? objectOf(wrapper.data)
          : wrapper

      const nestedManifest = objectOf(
        data.clip_manifest
      )

      const manifestGroups =
        nestedManifest.groups

      if (
        Array.isArray(manifestGroups) &&
        manifestGroups.length === 1
      ) {
        const group = makeGroupEntries(
          manifestGroups
        )[0]

        return {
          ...group,
          id: stringOf(wrapper.id) || group.id,
          status:
            stringOf(wrapper.status) ||
            group.status,
        }
      }

      const group =
        Array.isArray(data.clips) ||
        Boolean(data.group_id)
          ? data
          : objectOf(data.group)

      if (
        Object.keys(group).length > 0 &&
        Array.isArray(group.clips)
      ) {
        const entry = makeGroupEntries([group])[0]

        return {
          ...entry,
          id: stringOf(wrapper.id) || entry.id,
          status:
            stringOf(wrapper.status) ||
            entry.status,
        }
      }

      const id =
        stringOf(wrapper.id) ||
        stringOf(data.group_id) ||
        stringOf(data.instance_id) ||
        `item_${index + 1}`

      const voice = objectOf(data.voiceover)

      const filename =
        stringOf(voice.filename) ||
        stringOf(data.filename)

      return {
        id,

        label:
          stringOf(wrapper.label) ||
          stringOf(data.label) ||
          `Item ${index + 1}`,

        title:
          stringOf(data.title) ||
          stringOf(data.group_id) ||
          '',

        clips: [],

        audio: filename
          ? {
              filename,
              duration:
                secondsOf(voice.duration) ??
                secondsOf(data.duration),
            }
          : null,

        status:
          stringOf(wrapper.status) ||
          'completed',

        detailsAvailable: true,
      }
    })
}

function makeLiveEntries(
  items: unknown[],
): StackEntry[] {
  return items
    .slice(0, MAX_DISPLAY)
    .map((item, index) => {
      const row = objectOf(item)

      return {
        id:
          stringOf(row.id) ||
          `task_${index + 1}`,

        label:
          stringOf(row.label) ||
          `Item ${index + 1}`,

        title: '',
        clips: [],
        audio: null,

        status:
          stringOf(row.state) ||
          'waiting',

        detailsAvailable: false,
      }
    })
}

function resolveView(
  info: WorkflowStackInfo,
): StackView {
  const result = objectOf(info.result)

  const nested = objectOf(result.json)

  const manifest = objectOf(
    result.clip_manifest ??
    nested.clip_manifest
  )

  const itemExecution = objectOf(
    result.item_execution
  )

  const loop = objectOf(result.loop)
  const batch = objectOf(result.batch)

  const live = objectOf(
    result.item_execution_live
  )

  let mode = modeOf(info)
  let count: number | null = null
  let entries: StackEntry[] = []
  let hasMore = false
  let isSummary = false

  // Prefer actual complete group data.
  if (Array.isArray(manifest.groups)) {
    count = manifest.groups.length
    entries = makeGroupEntries(
      manifest.groups
    )

    if (count > 1) mode = 'groups'
  }

  // Actual voice-over array.
  if (
    count === null &&
    Array.isArray(result.voiceovers)
  ) {
    count = result.voiceovers.length

    entries = result.voiceovers
      .slice(0, MAX_DISPLAY)
      .map((item, index) => {
        const row = objectOf(item)

        const id =
          stringOf(row.group_id) ||
          `group_${String(index + 1).padStart(4, '0')}`

        return {
          id,
          label: letterOf(index),
          title: id,
          clips: [],
          audio: {
            filename:
              stringOf(row.filename) ||
              `${id}.mp3`,

            duration: secondsOf(
              row.duration
            ),
          },
          status:
            stringOf(row.status) ||
            'completed',
          detailsAvailable: true,
        }
      })

    if (count > 1) mode = 'groups'
  }

  // Actual item output data.
  if (
    count === null &&
    Array.isArray(result.items)
  ) {
    count = result.items.length
    entries = makeItemEntries(
      result.items
    )

    if (count > 1 && mode === 'single') {
      mode = 'items'
    }
  }

  // Important fix: inspect live items BEFORE collections.
  // Collections report counts but do not contain the
  // individual task names and execution statuses.
  if (
    count === null &&
    Array.isArray(live.items)
  ) {
    count =
      countOf(live.total) ??
      live.items.length

    entries = makeLiveEntries(
      live.items
    )

    isSummary = true

    if (
      count > 1 &&
      mode === 'single'
    ) {
      mode = stringOf(live.mode) === 'batch'
        ? 'batch'
        : /loop|repeat|subgraph/.test(
            stringOf(live.mode)
          )
          ? 'loop'
          : 'items'
    }
  }

  // Only counts are available from collection summaries.
  if (count === null) {
    const groupCount = collectionCount(
      result,
      [
        'clip_manifest.groups',
        'json.clip_manifest.groups',
        'voiceovers',
      ]
    )

    if (groupCount !== null) {
      count = groupCount
      isSummary = true

      if (count > 1) {
        mode = 'groups'
      }
    }
  }

  if (count === null) {
    count =
      countOf(itemExecution.output_items) ??
      countOf(itemExecution.input_elements) ??
      countOf(itemExecution.executions) ??
      countOf(loop.iterations) ??
      countOf(batch.total_parts) ??
      collectionCount(
        result,
        [
          'items',
          'elements',
          'json.items',
          'json.elements',
        ],
      )

    if (count !== null) {
      isSummary = true
    }
  }

  if (
    count !== null &&
    count > 1 &&
    mode === 'single'
  ) {
    const execution = stringOf(
      itemExecution.mode
    )

    mode =
      execution === 'batch'
        ? 'batch'
        : /loop|repeat|subgraph/.test(execution)
          ? 'loop'
          : 'items'
  }

  hasMore =
    Boolean(live.truncated) ||
    (
      count !== null &&
      count > entries.length
    )

  return {
    mode,
    count,
    entries,
    hasMore,
    isSummary,
  }
}

function modeLabel(mode: StackMode): string {
  switch (mode) {
    case 'groups': return 'Groups'
    case 'items': return 'Items'
    case 'item': return 'Item'
    case 'elements': return 'Elements'
    case 'element': return 'Element'
    case 'loop': return 'Loop'
    case 'batch': return 'Batch'
    case 'fetch': return 'Fetch'
    default: return ''
  }
}

function statusColor(status: string): string {
  switch (status) {
    case 'completed':
    case 'generated':
    case 'ready':
    case 'reused':
      return 'bg-emerald-500'

    case 'failed':
      return 'bg-red-500'

    case 'running':
      return 'bg-blue-500'

    default:
      return 'bg-slate-300 dark:bg-slate-500'
  }
}

export function WorkflowNodeStack({
  info,
  children,
}: {
  info?: WorkflowStackInfo
  children: ReactNode
}) {
  const [expanded, setExpanded] = useState(false)

  const [expandedIds, setExpandedIds] =
    useState<string[]>([])

  const view = useMemo<StackView>(() => {
    if (!info) {
      return {
        mode: 'single',
        count: null,
        entries: [],
        hasMore: false,
        isSummary: false,
      }
    }

    return resolveView(info)
  }, [info])

  const stacked = [
    'groups',
    'items',
    'elements',
    'loop',
    'batch',
  ].includes(view.mode)

  const label = modeLabel(view.mode)

  const toggleEntry = (id: string) => {
    setExpandedIds(current =>
      current.includes(id)
        ? current.filter(value => value !== id)
        : [...current, id]
    )
  }

  if (
    !stacked &&
    view.mode === 'single'
  ) {
    return <>{children}</>
  }

  return (
    <div className="relative isolate overflow-visible">
      {stacked && (
        <div
          aria-hidden="true"
          className="pointer-events-none absolute left-[41px] top-0 h-[108px] w-[108px]"
          style={{ zIndex: 0 }}
        >
          <div
            className="absolute inset-0 rounded-[21px] border-2 border-violet-300/65 bg-violet-100/85 shadow-[0_2px_12px_rgba(139,92,246,0.14)] dark:border-violet-500/60 dark:bg-violet-900/80"
            style={{
              transform: 'translate(17px, -15px)',
            }}
          />

          <div
            className="absolute inset-0 rounded-[21px] border-2 border-fuchsia-300/75 bg-fuchsia-50/95 shadow-[0_2px_9px_rgba(217,70,239,0.11)] dark:border-fuchsia-500/60 dark:bg-fuchsia-950/85"
            style={{
              transform: 'translate(11px, -10px)',
            }}
          />

          <div
            className="absolute inset-0 rounded-[21px] border-2 border-pink-300/80 bg-pink-50/95 shadow-[0_2px_7px_rgba(244,114,182,0.11)] dark:border-pink-500/60 dark:bg-pink-950/85"
            style={{
              transform: 'translate(5px, -5px)',
            }}
          />
        </div>
      )}

      <div
        className="relative"
        style={{ zIndex: 1 }}
      >
        {children}
      </div>

      {label && (
        <button
          type="button"
          aria-label={`Expand ${label}`}
          aria-expanded={expanded}
          title={`Expand ${label.toLowerCase()}`}
          onPointerDown={event =>
            event.stopPropagation()
          }
          onClick={event => {
            event.stopPropagation()
            setExpanded(current => !current)
          }}
          className="nodrag nopan nowheel absolute right-[20px] top-[-25px] z-[5] flex min-h-[22px] items-center gap-1 rounded-full border border-violet-200 bg-white/95 px-2 py-0.5 text-[10px] font-semibold text-violet-700 shadow-sm backdrop-blur-sm hover:bg-violet-50 dark:border-violet-700 dark:bg-slate-900/95 dark:text-violet-300"
        >
          {stacked && <Layers3 size={11} />}

          <span>{label}</span>

          {view.count !== null && (
            <span className="tabular-nums text-violet-500 dark:text-violet-400">
              {view.count}
            </span>
          )}

          {expanded
            ? <ChevronDown size={12} />
            : <ChevronRight size={12} />}
        </button>
      )}

      {expanded && (
        <div
          className="nodrag nopan nowheel absolute left-[calc(100%+28px)] top-[-18px] z-[100] w-[300px] max-w-[min(340px,75vw)] overflow-hidden rounded-2xl border border-[#e5e3ed] bg-white/95 text-slate-800 shadow-[0_14px_45px_rgba(20,20,40,0.16)] backdrop-blur-xl dark:border-[#414155] dark:bg-[#242832]/95 dark:text-slate-100"
          onPointerDown={event =>
            event.stopPropagation()
          }
          onClick={event =>
            event.stopPropagation()
          }
          onWheel={event =>
            event.stopPropagation()
          }
        >
          <div className="flex items-center justify-between border-b border-slate-100 px-3 py-3 dark:border-slate-700">
            <div className="flex items-center gap-2">
              <ListTree
                size={16}
                className="text-violet-600 dark:text-violet-300"
              />

              <span className="text-[12px] font-semibold">
                {label} Explorer
              </span>
            </div>

            {view.count !== null && (
              <span className="rounded-full bg-violet-50 px-2 py-0.5 text-[11px] font-semibold text-violet-700 dark:bg-violet-950/60 dark:text-violet-300">
                {view.count}
              </span>
            )}
          </div>

          <div className="nowheel max-h-[420px] space-y-1.5 overflow-y-auto p-2 [scrollbar-width:thin]">
            {view.entries.map((entry, index) => {
              const open = expandedIds.includes(
                entry.id
              )

              return (
                <div
                  key={`${entry.id}:${index}`}
                  className="overflow-hidden rounded-xl border border-slate-200/80 bg-white dark:border-slate-700 dark:bg-[#2b303c]"
                >
                  <button
                    type="button"
                    aria-expanded={open}
                    onClick={() =>
                      toggleEntry(entry.id)
                    }
                    className="nodrag nopan flex w-full cursor-pointer items-center gap-2 p-2 text-left hover:bg-violet-50/60 dark:hover:bg-violet-950/20"
                  >
                    <span className="grid size-8 shrink-0 place-items-center rounded-lg bg-violet-100 text-[12px] font-bold text-violet-700 dark:bg-violet-950/60 dark:text-violet-300">
                      {entry.label.length <= 3
                        ? entry.label
                        : index + 1}
                    </span>

                    <span className="min-w-0 flex-1">
                      <span className="block truncate text-[11px] font-semibold">
                        {entry.title || entry.label}
                      </span>

                      <span className="block truncate text-[10px] text-slate-500 dark:text-slate-400">
                        {entry.clips.length
                          ? `${entry.clips.length} clips`
                          : entry.id}

                        {entry.audio ? ' · MP3' : ''}
                      </span>
                    </span>

                    <span
                      title={entry.status}
                      className={`size-2 shrink-0 rounded-full ${statusColor(entry.status)}`}
                    />

                    {open
                      ? <ChevronDown size={14} />
                      : <ChevronRight size={14} />}
                  </button>

                  {open && (
                    <div className="border-t border-slate-100 px-2 pb-2 pt-1 dark:border-slate-700">
                      {entry.clips.length > 0 && (
                        <div className="space-y-1">
                          {entry.clips.map(clip => (
                            <div
                              key={clip.id}
                              title={clip.id}
                              className="flex items-center gap-2 rounded-lg px-2 py-1.5 text-[10px]"
                            >
                              <Film
                                size={12}
                                className="shrink-0 text-slate-400"
                              />

                              <span className="min-w-0 flex-1 truncate">
                                {clip.label}
                              </span>

                              <span className="shrink-0 font-mono text-slate-500">
                                {formatSeconds(
                                  clip.duration
                                )}
                              </span>
                            </div>
                          ))}
                        </div>
                      )}

                      {entry.audio && (
                        <div className="mt-1 flex items-center gap-2 rounded-lg bg-violet-50 px-2 py-2 text-[10px] text-violet-700 dark:bg-violet-950/30 dark:text-violet-300">
                          <AudioLines size={13} />

                          <span className="min-w-0 flex-1 truncate">
                            {entry.audio.filename}
                          </span>

                          <span className="shrink-0 font-mono">
                            {formatSeconds(
                              entry.audio.duration
                            )}
                          </span>
                        </div>
                      )}

                      {!entry.clips.length &&
                        !entry.audio && (
                          <p className="px-2 py-2 text-[10px] leading-4 text-slate-500 dark:text-slate-400">
                            {entry.detailsAvailable
                              ? 'No clip or audio details for this item.'
                              : `Execution state: ${entry.status}. Full output data is available in the node Output JSON.`}
                          </p>
                        )}
                    </div>
                  )}
                </div>
              )
            })}

            {!view.entries.length && (
              <div className="px-3 py-5 text-center text-[11px] leading-5 text-slate-500 dark:text-slate-400">
                {view.count !== null
                  ? `${view.count} ${label.toLowerCase()} detected. This run summary contains counts only; open Output JSON to inspect the saved collection.`
                  : 'No execution items available yet.'}
              </div>
            )}

            {view.hasMore && (
              <p className="px-2 py-2 text-center text-[10px] text-slate-500 dark:text-slate-400">
                Showing {view.entries.length}
                {view.count !== null
                  ? ` of ${view.count}`
                  : ''}
                {' '}items
              </p>
            )}
          </div>

          {view.isSummary && (
            <div className="border-t border-slate-100 px-3 py-2 text-[10px] leading-4 text-slate-500 dark:border-slate-700 dark:text-slate-400">
              Run summary view. Full clip and audio details are stored in the node artifact.
            </div>
          )}
        </div>
      )}
    </div>
  )
}

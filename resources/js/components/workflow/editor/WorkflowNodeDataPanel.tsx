
import {
  useEffect,
  useMemo,
  useRef,
  useState,
  type ReactNode,
  type PointerEvent as ReactPointerEvent,
  type KeyboardEvent as ReactKeyboardEvent,
} from 'react'
import {
  ArrowRight,
  ChevronDown,
  ChevronRight,
  Copy,
  GripVertical,
  LoaderCircle,
  Play,
  RefreshCw,
  Search,
  X,
  Zap,
} from 'lucide-react'

import { api, fileUrl } from '../../../lib/api'
import { WorkflowToolIcon } from '../icons/WorkflowToolIcon'
import type { WorkflowStudioState } from '../useWorkflowStudio'
import type { WorkflowRun } from '../workflowTypes'
import { getNodeUI } from '../nodeRegistry'
import {
  formatJSON,
  lightButton,
  titleize,
} from './WorkflowNodeFields'
import { WorkflowVariablesContext } from './WorkflowNodeInputTree'
import NodeProgress from './NodeProgress'
import { WorkflowAudioPreview } from '../preview/WorkflowAudioPreview'
import { WorkflowBrowserPreview } from '../preview/WorkflowBrowserPreview'

type JsonObject = Record<string, unknown>
type DataView = 'schema' | 'table' | 'json'

type ResolvedArtifact = {
  value: unknown
  runId: number
  historical: boolean
}

type ArtifactMap = Record<string, ResolvedArtifact>

type InspectorSource = {
  id: string
  label: string
  value: unknown
  runId?: number
}

function objectOf(value: unknown): JsonObject {
  return value !== null &&
    typeof value === 'object' &&
    !Array.isArray(value)
    ? value as JsonObject
    : {}
}

function displayValue(value: unknown): string {
  if (value === undefined) return '—'
  if (value === null) return 'null'
  if (typeof value === 'string') return value

  if (typeof value === 'object') {
    try {
      return JSON.stringify(value)
    } catch {
      return '[Object]'
    }
  }

  return String(value)
}

function dataRows(value: unknown): JsonObject[] {
  if (value == null) return []

  if (Array.isArray(value)) {
    return value.map(item => {
      const object = objectOf(item)
      return Object.keys(object).length ? object : { value: item }
    })
  }

  const object = objectOf(value)

  for (const key of ['items', 'data', 'rows']) {
    if (Array.isArray(object[key])) {
      return dataRows(object[key])
    }
  }

  return [Object.keys(object).length ? object : { value }]
}

function itemCountLabel(value: unknown): string {
  const count = dataRows(value).length
  return `${count} ${count === 1 ? 'item' : 'items'}`
}

function EmptyData({
  title,
  message,
  action,
  icon,
}: {
  title: string
  message: string
  action?: ReactNode
  icon?: ReactNode
}) {
  return (
    <div className="flex min-h-[230px] h-full flex-col items-center justify-center px-5 text-center">
      <div className="mb-3 text-[#666] dark:text-[#b8bec7]">
        {icon ?? <ArrowRight size={28} />}
      </div>

      <p className="text-[14px] font-medium text-[#333] dark:text-white">
        {title}
      </p>

      <p className="mt-3 max-w-[300px] text-[12px] leading-6 text-[#777] dark:text-[#b8bec7]">
        {message}
      </p>

      {action && <div className="mt-4">{action}</div>}
    </div>
  )
}

function SchemaBranch({
  name,
  value,
  level = 0,
}: {
  name: string
  value: unknown
  level?: number
}) {
  const nested = value !== null && typeof value === 'object'
  const array = Array.isArray(value)

  const entries: [string, unknown][] = array
    ? value.slice(0, 50).map((item, index) => [
        String(index),
        item,
      ])
    : Object.entries(objectOf(value)).slice(0, 100)

  const kind = array
    ? '[]'
    : nested
      ? '{}'
      : typeof value === 'string'
        ? 'Aa'
        : typeof value === 'number'
          ? '#'
          : '•'

  const title = (
    <span className="flex min-w-0 items-center gap-2 py-1.5 text-[12px]">
      <span className="shrink-0 rounded border border-[#e2e2e6] bg-white px-1.5 py-0.5 font-mono text-[10px] text-[#777] dark:border-[#374151] dark:bg-cl-dark-panel">
        {kind}
      </span>

      <span className="shrink-0 font-medium text-[#333] dark:text-white">
        {name}
      </span>

      {nested ? (
        <span className="text-[11px] text-[#888]">
          {array ? `${value.length} items` : `${entries.length} fields`}
        </span>
      ) : (
        <span
          className="min-w-0 truncate text-[#666] dark:text-[#b8bec7]"
          title={displayValue(value)}
        >
          {displayValue(value)}
        </span>
      )}
    </span>
  )

  if (!nested || level >= 6) {
    return <div className="min-w-0">{title}</div>
  }

  return (
    <details className="group/branch min-w-0" open={level < 2}>
      <summary className="flex cursor-pointer list-none items-center gap-1 rounded-md hover:bg-[#ececec] dark:hover:bg-[#263142] [&::-webkit-details-marker]:hidden">
        <ChevronRight
          size={13}
          className="shrink-0 text-[#888] transition-transform group-open/branch:rotate-90"
        />
        {title}
      </summary>

      <div className="ml-[6px] border-l border-dashed border-[#d9d9df] pl-3 dark:border-[#374151]">
        {entries.map(([key, item]) => (
          <SchemaBranch
            key={key}
            name={array ? `Item ${Number(key) + 1}` : key}
            value={item}
            level={level + 1}
          />
        ))}

        {array && value.length > 50 && (
          <p className="py-2 text-[11px] text-[#888]">
            Showing the first 50 items
          </p>
        )}
      </div>
    </details>
  )
}

function DataInspector({
  value,
  view,
  query,
  onCopy,
}: {
  value: unknown
  view: DataView
  query: string
  onCopy: () => void
}) {
  const rows = useMemo(() => dataRows(value), [value])
  const search = query.trim().toLowerCase()

  const matching = useMemo(
    () => search
      ? rows.filter(row =>
          JSON.stringify(row).toLowerCase().includes(search),
        )
      : rows,
    [rows, search],
  )

  if (value == null) {
    return (
      <EmptyData
        title="No data"
        message="No saved execution data is available."
      />
    )
  }

  if (view === 'json') {
    return (
      <div className="relative p-4">
        <button
          type="button"
          onClick={onCopy}
          title="Copy JSON"
          className="absolute right-4 top-4 z-10 rounded-lg border border-[#e2e2e6] bg-white p-2 text-[#555] dark:border-[#374151] dark:bg-cl-dark-panel dark:text-white"
        >
          <Copy size={15} />
        </button>

        <pre className="overflow-auto whitespace-pre-wrap break-words pr-10 font-mono text-[12px] leading-6 text-[#444] dark:text-[#d5d9e0]">
          {formatJSON(search ? matching : value)}
        </pre>
      </div>
    )
  }

  if (view === 'table') {
    const visible = matching.slice(0, 500)
    const columns = [
      ...new Set(visible.flatMap(row => Object.keys(row))),
    ].slice(0, 50)

    if (!visible.length) {
      return (
        <p className="p-4 text-xs text-[#888]">
          No matching data.
        </p>
      )
    }

    return (
      <div className="overflow-auto p-3">
        <table className="w-full min-w-[300px] border-collapse text-left text-[12px]">
          <thead>
            <tr>
              {columns.map(column => (
                <th
                  key={column}
                  className="sticky top-0 whitespace-nowrap border border-[#dedee4] bg-[#f1f1f3] p-2 font-semibold text-[#333] dark:border-[#374151] dark:bg-[#263142] dark:text-white"
                >
                  {column}
                </th>
              ))}
            </tr>
          </thead>

          <tbody>
            {visible.map((row, index) => (
              <tr key={index}>
                {columns.map(column => (
                  <td
                    key={column}
                    title={displayValue(row[column])}
                    className="max-w-[280px] truncate border border-[#dedee4] p-2 text-[#555] dark:border-[#374151] dark:text-[#c9ced7]"
                  >
                    {displayValue(row[column])}
                  </td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>

        {matching.length > 500 && (
          <p className="p-2 text-[11px] text-[#888]">
            Showing 500 of {matching.length} items.
          </p>
        )}
      </div>
    )
  }

  if (!matching.length) {
    return (
      <p className="p-4 text-xs text-[#888]">
        No matching data.
      </p>
    )
  }

  return (
    <div className="space-y-2 overflow-auto p-3">
      {matching.slice(0, 50).map((record, index) => (
        <details
          key={index}
          open={index === 0}
          className="rounded-lg"
        >
          <summary className="cursor-pointer rounded-lg px-2 py-2 text-[12px] font-medium text-[#444] hover:bg-[#ededed] dark:text-white dark:hover:bg-[#263142]">
            {matching.length > 1 ? `Item ${index + 1}` : 'Fields'}
          </summary>

          <div className="pl-3">
            {Object.entries(record).map(([key, item]) => (
              <SchemaBranch
                key={key}
                name={key}
                value={item}
              />
            ))}
          </div>
        </details>
      ))}

      {matching.length > 50 && (
        <p className="p-2 text-[11px] text-[#888]">
          Showing 50 of {matching.length} items.
        </p>
      )}
    </div>
  )
}

export function WorkflowNodePanelDivider({
  side,
  onPointerDown,
  onKeyDown,
}: {
  side: 'input' | 'output'
  onPointerDown: (
    event: ReactPointerEvent<HTMLDivElement>,
    side: 'input' | 'output',
  ) => void
  onKeyDown: (
    event: ReactKeyboardEvent<HTMLDivElement>,
    side: 'input' | 'output',
  ) => void
}) {
  return (
    <div
      role="separator"
      aria-label={`Resize ${side} and parameters panels`}
      aria-orientation="vertical"
      aria-valuemin={15}
      aria-valuemax={85}
      tabIndex={0}
      onPointerDown={event => onPointerDown(event, side)}
      onKeyDown={event => onKeyDown(event, side)}
      className="group relative z-20 hidden w-[9px] cursor-col-resize touch-none items-stretch justify-center bg-white outline-none hover:bg-violet-50 dark:bg-cl-dark-panel lg:flex"
    >
      <span className="pointer-events-none absolute inset-y-0 left-1/2 w-px -translate-x-1/2 bg-[#dddde2] group-hover:bg-violet-400" />

      <span className="pointer-events-none absolute top-0 left-1/2 z-30 grid h-6 w-9 -translate-x-1/2 place-items-center rounded-b-lg border border-t-0 border-[#dddde2] bg-white text-[#999] shadow-sm dark:border-[#374151] dark:bg-cl-dark-panel">
        <GripVertical size={17} className="rotate-90" />
      </span>
    </div>
  )
}

type Props = {
  side: 'input' | 'output'
  studio: WorkflowStudioState
  mobilePanel: 'input' | 'parameters' | 'output'
  inputValue: unknown
  outputValue: unknown
  loadingData: boolean
  isEntryTrigger: boolean
  disableExecute: boolean
  hasExecuteStep: boolean
  onRun: () => void | Promise<unknown>
  onExecute: () => void | Promise<unknown>
  onRefresh: () => void | Promise<unknown>
  onCopyStatus: (text: string) => void
}

export function WorkflowNodeDataPanel({
  side,
  studio,
  mobilePanel,
  inputValue,
  outputValue,
  loadingData,
  isEntryTrigger,
  disableExecute,
  hasExecuteStep,
  onRun,
  onExecute,
  onRefresh,
  onCopyStatus,
}: Props) {
  const {
    selected,
    catalog,
    nodes,
    sources,
    sourceId,
    projectId,
    run,
  } = studio

  const [view, setView] = useState<DataView>('schema')
  const [query, setQuery] = useState('')
  const [searchOpen, setSearchOpen] = useState(false)
  const [selectedInputId, setSelectedInputId] = useState('')
  const [showNextNodes, setShowNextNodes] = useState(true)
  const [resolved, setResolved] = useState<ArtifactMap>({})
  const [resolving, setResolving] = useState(false)
  const [resolutionError, setResolutionError] = useState('')
  const [refreshVersion, setRefreshVersion] = useState(0)

  const requestRef = useRef(0)

  const left = side === 'input'
  const selectedId = selected?.id ?? null
  const dependencyKey = selected?.depends_on.join('|') ?? ''

  const activeWorkflowId = studio.activeId

  const runCandidates = useMemo(() => {
    const known = new Map<number, WorkflowRun>()

    for (const candidate of studio.runs) {
      if (candidate.workflow_id === activeWorkflowId) {
        known.set(candidate.id, candidate)
      }
    }

    if (run && run.workflow_id === activeWorkflowId) {
      known.set(run.id, run)
    }

    return [...known.values()].sort((a, b) => b.id - a.id)
  }, [studio.runs, run, activeWorkflowId])

  // Every node may have a different most recent valid execution.
  // Never assume that the newest workflow run contains all outputs.
  useEffect(() => {
    if (!selectedId || activeWorkflowId == null) {
      setResolved({})
      setResolving(false)
      return
    }

    const request = ++requestRef.current
    let cancelled = false

    const fetchData = async () => {
      setResolving(true)
      setResolutionError('')

      const ids = left
        ? selected?.depends_on ?? []
        : [selectedId]

      try {
        let history: WorkflowRun[] = []

        try {
          history = await api<WorkflowRun[]>(
            `/workflows/${projectId}/runs`,
          )
        } catch {
          history = runCandidates
        }

        const byId = new Map<number, WorkflowRun>()

        for (const candidate of [
          ...history,
          ...runCandidates,
        ]) {
          if (candidate.workflow_id === activeWorkflowId) {
            byId.set(candidate.id, candidate)
          }
        }

        const sortedRuns = [...byId.values()]
          .sort((a, b) => b.id - a.id)

        const results = await Promise.all(
          ids.map(async nodeId => {
            const node = nodes.find(item => item.id === nodeId)

            if (!node) return null

            for (const candidate of sortedRuns) {
              const summary = candidate.results?.[nodeId]

              if (
                !summary ||
                summary.state !== 'completed' ||
                (summary.type && summary.type !== node.type)
              ) {
                continue
              }

              try {
                const value = await api<unknown>(
                  `/workflows/${projectId}/runs/${candidate.id}/artifacts/${encodeURIComponent(nodeId)}`,
                )

                return [
                  nodeId,
                  {
                    value,
                    runId: candidate.id,
                    historical: candidate.id !== run?.id,
                  },
                ] as const
              } catch {
                // This run can have a summary but no usable artifact.
                // Check the next older completed run.
              }
            }

            return null
          }),
        )

        if (cancelled || request !== requestRef.current) {
          return
        }

        const next: ArtifactMap = {}

        for (const entry of results) {
          if (entry) next[entry[0]] = entry[1]
        }

        setResolved(next)
      } catch (error) {
        if (!cancelled && request === requestRef.current) {
          setResolutionError(
            error instanceof Error
              ? error.message
              : String(error),
          )
        }
      } finally {
        if (!cancelled && request === requestRef.current) {
          setResolving(false)
        }
      }
    }

    void fetchData()

    return () => {
      cancelled = true
      requestRef.current += 1
    }
  }, [
    projectId,
    activeWorkflowId,
    selectedId,
    dependencyKey,
    run?.id,
    run?.results,
    runCandidates,
    nodes,
    left,
    refreshVersion,
  ])

  const inputMap = objectOf(inputValue)

  const inputSources: InspectorSource[] =
    (selected?.depends_on ?? []).map(id => {
      const node = nodes.find(item => item.id === id)

      const custom = node?.settings.__cliptora_ui_label

      const label =
        typeof custom === 'string' && custom.trim()
          ? custom.trim()
          : catalog.find(item => item.type === node?.type)?.label ??
            node?.type ??
            'Previous node'

      const artifact = resolved[id]

      return {
        id,
        label,
        value: artifact?.value ?? inputMap[id],
        runId: artifact?.runId,
      }
    })

  const activeInput =
    inputSources.find(item => item.id === selectedInputId) ??
    inputSources[0]

  const selectedOutput = selectedId
    ? resolved[selectedId]
    : undefined

  const source = sources.find(item => item.id === sourceId) ?? null

  const sourceMediaUrl = source
    ? studio.previewMedia
      ? fileUrl(studio.previewMedia.id)
      : `/api/v1/workflows/${projectId}/sources/${source.id}/stream`
    : undefined

  const CustomInput = selected
    ? getNodeUI(selected.type)?.Input
    : undefined

  const CustomOutput = selected
    ? getNodeUI(selected.type)?.Output
    : undefined

  const downstream = selected
    ? nodes.filter(node => node.depends_on.includes(selected.id))
    : []

  const sourcePreview =
    left &&
    inputSources.length === 0 &&
    source &&
    (
      selected?.type === 'core.video_source' ||
      Boolean(CustomInput)
    )
      ? {
          filename: source.filename,
          size_bytes: source.size_bytes,
          ...(source.created_at
            ? { created_at: source.created_at }
            : {}),
        }
      : null

  const rawValue = left
    ? activeInput?.value ?? sourcePreview
    : selectedOutput?.value ?? outputValue

  const formatter = !left && selected
    ? getNodeUI(selected.type)?.formatOutput
    : undefined

  const value =
    rawValue != null && formatter
      ? formatter(rawValue)
      : rawValue

  const known = value != null
  const dataRunId = left
    ? activeInput?.runId
    : selectedOutput?.runId ?? (known ? run?.id : undefined)

  const historical =
    dataRunId != null &&
    run?.id != null &&
    dataRunId !== run.id

  const nodeStatus = selectedId
    ? run?.results?.[selectedId]
    : undefined

  const nodeRunning =
    !left &&
    run?.state === 'running' &&
    (
      nodeStatus?.state === 'running' ||
      (
        run.current_node === selectedId &&
        nodeStatus?.state !== 'completed'
      )
    )

  const waitingForOutput =
    nodeRunning || (!left && run?.state === 'queued')

  const progressLabel = selected
    ? typeof selected.settings.__cliptora_ui_label === 'string' &&
      selected.settings.__cliptora_ui_label.trim()
      ? selected.settings.__cliptora_ui_label.trim()
      : catalog.find(item => item.type === selected.type)?.label ??
        selected.type
    : 'Node execution'

  const copyData = async () => {
    try {
      await navigator.clipboard.writeText(formatJSON(value))
      onCopyStatus(`${side.toUpperCase()} JSON copied`)
    } catch {
      onCopyStatus('Clipboard permission required')
    }
  }

  const refresh = () => {
    setRefreshVersion(version => version + 1)
    void onRefresh()
  }

  const hasAudio =
    selected?.type === 'audio.extract' ||
    selected?.type === 'audio.edge_tts_groups' ||
    Array.isArray(objectOf(rawValue).voiceovers) ||
    Array.isArray(objectOf(rawValue).audio_files)

  const hasBrowser =
    selected?.type === 'ai.agent' ||
    selected?.type === 'browser.playwright' ||
    selected?.type === 'browser.bot' ||
    selected?.type === 'browser.selenium'

  return (
    <section
      aria-label={`${side.toUpperCase()} data`}
      className={`min-h-0 min-w-0 w-full flex-col overflow-hidden rounded-b-2xl bg-[#f7f7f7] dark:bg-[#1f2937] ${
        mobilePanel === side ? 'flex' : 'hidden'
      } lg:flex`}
    >
      <div className="flex min-h-[54px] shrink-0 items-center justify-between gap-2 border-b border-[#e3e3e3] px-3 dark:border-[#374151]">
        <span className="text-[12px] font-medium tracking-[0.13em] text-[#777] dark:text-[#b8bec7]">
          {side.toUpperCase()}
        </span>

        <div className="flex items-center gap-2">
          <button
            type="button"
            title="Search data"
            onClick={() => setSearchOpen(open => !open)}
            className="grid size-8 place-items-center rounded-md text-[#666] hover:bg-[#e9e9e9] dark:text-white"
          >
            <Search size={16} />
          </button>

          <div className="flex rounded-lg bg-[#e9e9eb] p-[3px] dark:bg-[#263142]">
            {(['schema', 'table', 'json'] as const).map(mode => (
              <button
                type="button"
                key={mode}
                onClick={() => setView(mode)}
                className={`rounded-md px-2.5 py-1.5 text-[12px] capitalize ${
                  view === mode
                    ? 'bg-white font-medium text-[#222] shadow-sm dark:bg-cl-dark-panel dark:text-white'
                    : 'text-[#666] dark:text-[#b8bec7]'
                }`}
              >
                {mode === 'json' ? 'JSON' : titleize(mode)}
              </button>
            ))}
          </div>
        </div>
      </div>

      {searchOpen && (
        <div className="flex gap-2 border-b border-[#e7e7e7] p-2 dark:border-[#374151]">
          <input
            autoFocus
            type="search"
            value={query}
            onChange={event => setQuery(event.target.value)}
            placeholder="Search fields and values..."
            className="min-w-0 flex-1 rounded-md border border-[#ddd] bg-white px-3 py-2 text-xs outline-none dark:border-[#374151] dark:bg-cl-dark-panel dark:text-white"
          />

          <button
            type="button"
            onClick={() => {
              setSearchOpen(false)
              setQuery('')
            }}
            aria-label="Close search"
          >
            <X size={16} />
          </button>
        </div>
      )}

      {!left && selected && (
        <NodeProgress
          run={run}
          nodeId={selected.id}
          label={progressLabel}
          className="mx-3 mt-3"
        />
      )}

      {known && (
        <div className="flex min-h-[35px] shrink-0 items-center justify-between gap-2 border-b border-[#e8e8e8] px-3 text-[11px] text-[#777] dark:border-[#374151] dark:text-[#b8bec7]">
          <span>{itemCountLabel(value)}</span>

          <div className="flex items-center gap-2">
            {dataRunId != null && (
              <span
                title={historical
                  ? 'Saved output from an earlier execution'
                  : 'Output from the selected execution'}
                className="rounded-md border border-[#e0e0e5] px-2 py-1 dark:border-[#374151]"
              >
                Run #{dataRunId}
                {historical ? ' · Saved' : ''}
              </span>
            )}

            <button
              type="button"
              onClick={refresh}
              title="Refresh saved artifacts"
              aria-label="Refresh data"
              className="hover:text-[#222] dark:hover:text-white"
            >
              <RefreshCw
                size={14}
                className={resolving || loadingData ? 'animate-spin' : ''}
              />
            </button>
          </div>
        </div>
      )}

      {historical && (
        <div className="border-b border-[#e8e8e8] px-3 py-2 text-[11px] leading-5 text-[#777] dark:border-[#374151] dark:text-[#b8bec7]">
          Showing the last available saved output from Run #{dataRunId}.
          This is not a new execution result.
        </div>
      )}

      {resolutionError && (
        <p className="px-3 py-2 text-[11px] text-red-600">
          {resolutionError}
        </p>
      )}

      {left && inputSources.length > 1 && (
        <div className="flex items-center gap-2 border-b border-[#e8e8e8] px-3 py-2 dark:border-[#374151]">
          <span className="shrink-0 text-[11px] text-[#777]">
            Data from
          </span>

          <select
            value={activeInput?.id ?? ''}
            onChange={event => setSelectedInputId(event.target.value)}
            className="min-w-0 flex-1 rounded-md border border-[#ddd] bg-white px-2 py-1.5 text-xs dark:border-[#374151] dark:bg-cl-dark-panel dark:text-white"
          >
            {inputSources.map(item => (
              <option key={item.id} value={item.id}>
                {item.label}
              </option>
            ))}
          </select>
        </div>
      )}

      {!left && hasBrowser && (
        <div className="h-[255px] shrink-0 border-b border-[#e4e4e6] bg-white dark:border-[#374151] dark:bg-cl-dark-panel">
          <WorkflowBrowserPreview
            projectId={projectId}
            runId={run?.id}
            runState={run?.state}
            currentNode={run?.current_node}
            compact
          />
        </div>
      )}

      {!left && hasAudio && (
        <div className="h-[min(48vh,430px)] min-h-[220px] shrink-0 border-b border-[#e4e4e6] bg-white dark:border-[#374151] dark:bg-cl-dark-panel">
          <WorkflowAudioPreview
            key={`${selectedId}:${dataRunId ?? 'preview'}`}
            projectId={projectId}
            runId={dataRunId}
            result={value}
            defaultFilter={
              selected?.type === 'audio.extract'
                ? 'extracted'
                : 'voiceover'
            }
            compact
            showFilters={false}
          />
        </div>
      )}

      <div className="min-h-0 flex-1 overflow-y-auto rounded-b-2xl [scrollbar-width:thin]">
        {left && view === 'schema' && inputSources.length === 0 && (
          <>
            {CustomInput && !query.trim() && (
              <CustomInput
                source={source}
                hasUpstream={false}
              />
            )}

            {!CustomInput && (
              <p className="p-4 text-xs text-[#888]">
                No previous nodes connected.
              </p>
            )}

            <div className="px-3">
              <WorkflowVariablesContext studio={studio} />
            </div>
          </>
        )}

        {left && inputSources.length > 0 && (
          resolving && !known
            ? (
              <div className="flex items-center justify-center gap-2 p-8 text-xs text-[#888]">
                <LoaderCircle size={15} className="animate-spin" />
                Loading saved input...
              </div>
            )
            : known
              ? (
                <DataInspector
                  value={value}
                  view={view}
                  query={query}
                  onCopy={() => void copyData()}
                />
              )
              : (
                <EmptyData
                  title="No input data"
                  message="No completed upstream artifact was found in the available execution history."
                />
              )
        )}

        {left && inputSources.length === 0 && view !== 'schema' && (
          <DataInspector
            value={value}
            view={view}
            query={query}
            onCopy={() => void copyData()}
          />
        )}

        {!left && (
          <>
            {view === 'schema' && downstream.length > 0 && (
              <div className="border-b border-[#e5e5e8] px-3 py-3 dark:border-[#374151]">
                <button
                  type="button"
                  onClick={() => setShowNextNodes(open => !open)}
                  className="flex items-center gap-2 text-[12px] font-medium text-[#444] dark:text-white"
                >
                  {showNextNodes
                    ? <ChevronDown size={16} />
                    : <ChevronRight size={16} />}

                  Next nodes ({downstream.length})
                </button>

                {showNextNodes && (
                  <div className="space-y-1 pt-3">
                    {downstream.map(node => {
                      const custom = node.settings.__cliptora_ui_label
                      const label =
                        typeof custom === 'string' && custom.trim()
                          ? custom.trim()
                          : catalog.find(item => item.type === node.type)?.label ??
                            node.type

                      return (
                        <button
                          type="button"
                          key={node.id}
                          onClick={() => studio.setSelectedId(node.id)}
                          className="flex w-full items-center gap-2 rounded-lg px-2 py-2 text-left hover:bg-[#ececec] dark:hover:bg-[#263142]"
                        >
                          <WorkflowToolIcon
                            type={node.type}
                            label={label}
                            size={19}
                          />

                          <span className="min-w-0 flex-1 truncate text-xs text-[#444] dark:text-white">
                            {label}
                          </span>

                          <span className="text-[10px] text-[#888]">
                            {run?.results?.[node.id]?.state ?? 'Not executed'}
                          </span>
                        </button>
                      )
                    })}
                  </div>
                )}
              </div>
            )}

            {resolving && !known ? (
              <div className="flex items-center justify-center gap-2 p-8 text-xs text-[#888]">
                <LoaderCircle size={15} className="animate-spin" />
                Restoring saved output...
              </div>
            ) : known ? (
              CustomOutput && view === 'schema' && !query.trim()
                ? (
                  <CustomOutput
                    value={value}
                    mediaUrl={sourceMediaUrl}
                    projectId={projectId}
                    runId={dataRunId}
                    node={selected ?? undefined}
                    working={studio.working}
                    onSettingChange={studio.updateSelectedSetting}
                    onRegenerate={selected
                      ? () => studio.testStep(selected.id)
                      : undefined}
                  />
                )
                : (
                  <DataInspector
                    value={value}
                    view={view}
                    query={query}
                    onCopy={() => void copyData()}
                  />
                )
            ) : waitingForOutput ? (
              <p className="p-8 text-center text-xs leading-6 text-[#777]">
                The output will appear when execution finishes.
              </p>
            ) : (
              <EmptyData
                title={isEntryTrigger
                  ? 'No trigger output'
                  : 'No output data'}
                icon={isEntryTrigger
                  ? <Zap size={22} />
                  : undefined}
                message="No completed output artifact was found in the available runs."
                action={
                  <button
                    type="button"
                    disabled={disableExecute}
                    onClick={() => {
                      if (hasExecuteStep) {
                        void onExecute()
                      } else {
                        void onRun()
                      }
                    }}
                    className={lightButton}
                  >
                    <Play size={13} />
                    {hasExecuteStep ? 'Execute step' : 'Run workflow'}
                  </button>
                }
              />
            )}
          </>
        )}
      </div>
    </section>
  )
}

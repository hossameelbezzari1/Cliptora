import { useEffect, useMemo, useRef, useState } from 'react'
import { WorkflowExecutionCanvas, buildWorkflowEdges } from '../canvas/WorkflowCanvas'
import { buildWorkflowPresentation } from '../useWorkflowStudio'
import type { WorkflowNode, WorkflowRun } from '../workflowTypes'
import { runStatus, selectRunHistory, type RunFilter } from './runHistory'
import {
  AlertCircle,
  AudioLines,
  Check,
  Download,
  Filter,
  ArrowLeft,
  ChevronDown,
  ChevronRight,
  CircleCheck,
  CirclePause,
  CircleX,
  Clock3,
  Ban,
  History,
  Maximize,
  MonitorPlay,
  RotateCcw,
  Scissors,
  X,
  ZoomIn,
  ZoomOut,
} from 'lucide-react'
import NodeProgress from '../editor/NodeProgress'
import { WorkflowRunItemHealth, type WorkflowRunNodeHealth } from '../editor/WorkflowRunItemHealth'
import { WorkflowAudioPreview } from '../preview/WorkflowAudioPreview'
import { WorkflowBrowserPreview } from '../preview/WorkflowBrowserPreview'
import type { WorkflowStudioState } from '../useWorkflowStudio'
import { api } from '../../../lib/api'

type Dict = Record<string, unknown>
const statusStyles = {
  completed: { Icon: CircleCheck, color: 'text-emerald-700 dark:text-emerald-300' },
  failed: { Icon: CircleX, color: 'text-red-700 dark:text-red-300' },
  running: { Icon: Clock3, color: 'text-blue-700 dark:text-blue-300' },
  waiting_input: { Icon: CirclePause, color: 'text-amber-800 dark:text-amber-300' },
  cancelled: { Icon: Ban, color: 'text-neutral-600 dark:text-neutral-400' },
  unknown: { Icon: AlertCircle, color: 'text-neutral-600 dark:text-neutral-400' },
}

const filters: { value: RunFilter; label: string }[] = [
  { value: 'all', label: 'All executions' },
  { value: 'completed', label: 'Succeeded' },
  { value: 'failed', label: 'Error' },
  { value: 'running', label: 'Running / queued' },
  { value: 'waiting_input', label: 'Waiting for input' },
  { value: 'cancelled', label: 'Cancelled' },
]

const asDict = (value: unknown): Dict | null => value !== null && typeof value === 'object' && !Array.isArray(value) ? value as Dict : null
const getString = (obj: Dict | null, ...keys: string[]): string => {
  if (!obj) return ''
  for (const key of keys) {
    const value = obj[key]
    if (typeof value === 'string' && value.trim()) return value.trim()
    if (typeof value === 'number' && Number.isFinite(value)) return String(value)
  }
  return ''
}
const getNumber = (obj: Dict | null, ...keys: string[]): number | null => {
  if (!obj) return null
  for (const key of keys) {
    const value = obj[key]
    if (typeof value === 'number' && Number.isFinite(value)) return value
    if (typeof value === 'string' && value.trim() && Number.isFinite(Number(value))) return Number(value)
  }
  return null
}
const asArray = (value: unknown): unknown[] | null => Array.isArray(value) ? value : null

function getDate(obj: Dict | null, keys: string[]): Date | null {
  for (const key of keys) {
    const raw = obj?.[key]
    if (typeof raw !== 'string' && typeof raw !== 'number') continue
    const date = typeof raw === 'number' ? new Date(raw < 1e12 ? raw * 1000 : raw) : new Date(raw)
    if (!Number.isNaN(date.getTime())) return date
  }
  return null
}

function formatDate(item: unknown): string {
  const obj = asDict(item)
  const date = getDate(obj, ['started_at', 'startedAt', 'created_at', 'createdAt', 'start_time', 'timestamp', 'updated_at'])
  if (!date) return 'Date unavailable'
  return new Intl.DateTimeFormat('en-US', {
    month: 'short', day: 'numeric', hour: '2-digit', minute: '2-digit', second: '2-digit', hourCycle: 'h23',
  }).format(date)
}

function getDuration(item: unknown): string {
  const obj = asDict(item)
  let ms = getNumber(obj, 'duration_ms', 'durationMs', 'elapsed_ms', 'elapsedMs', 'execution_time_ms')
  if (ms === null) {
    const start = getDate(obj, ['started_at', 'startedAt', 'created_at', 'createdAt'])
    const end = getDate(obj, ['finished_at', 'finishedAt', 'completed_at', 'completedAt', 'ended_at'])
    if (start && end) ms = Math.max(0, end.getTime() - start.getTime())
  }
  if (ms === null) return ''
  if (ms < 1000) return `${Math.round(ms)}ms`
  if (ms < 60_000) return `${(ms / 1000).toFixed(ms < 10_000 ? 2 : 1).replace(/\.?0+$/, '')}s`
  return `${Math.floor(ms / 60_000)}m ${Math.floor((ms % 60_000) / 1000)}s`
}

function getOutputSize(item: unknown): string {
  const bytes = getNumber(asDict(item), 'total_bytes', 'output_bytes', 'size_bytes', 'data_size', 'data_size_bytes')
  if (bytes === null) return ''
  if (bytes < 1024) return `${bytes}B`
  if (bytes < 1024 * 1024) return `${Math.round(bytes / 1024)}KB`
  return `${(bytes / (1024 * 1024)).toFixed(1)}MB`
}

function stateLabel(state: string): string {
  if (state === 'completed' || state === 'succeeded' || state === 'success') return 'Succeeded'
  if (state === 'failed' || state === 'error') return 'Error'
  if (state === 'waiting_input') return 'Waiting for input'
  if (state === 'cancelling') return 'Cancelling'
  if (state === 'running' || state === 'queued') return state === 'queued' ? 'Queued' : 'Running'
  if (state === 'cancelled') return 'Cancelled'
  return state || 'Unknown'
}

/** Prefer immutable run snapshots; never silently substitute a current graph. */
function readExecutionNodes(run: unknown, current: WorkflowNode[], explicitNodes?: unknown, explicitEdges?: unknown): { nodes: WorkflowNode[]; fallback: boolean } {
  const queue: unknown[] = [run]
  const seen = new Set<unknown>()
  const parseNodes = (raw: unknown[], edges: unknown[] = []): WorkflowNode[] => raw.flatMap((entry, index) => {
    const row = asDict(entry), data = asDict(row?.data)
    const id = getString(row, 'id', 'node_id', 'key')
    if (!row || !id) return []
    const type = getString(data, 'nodeType', 'type') || getString(row, 'type') || 'unknown'
    const settings = { ...(asDict(row.settings) ?? asDict(data?.settings) ?? {}) }
    const label = getString(data, 'label') || getString(row, 'label')
    if (label && !settings.__cliptora_ui_label) settings.__cliptora_ui_label = label
    const incoming = edges.map(asDict).filter(edge => getString(edge, 'target', 'to') === id)
    const deps = asArray(row.depends_on)?.filter((value): value is string => typeof value === 'string') ?? incoming.map(edge => getString(edge, 'source', 'from')).filter(Boolean)
    if (incoming.length) {
      for (const [key, field] of [['__cliptora_ui_source_handles', 'sourceHandle'], ['__cliptora_ui_target_handles', 'targetHandle']] as const) {
        const handles = { ...asDict(settings[key]) }
        for (const edge of incoming) { const source = getString(edge, 'source', 'from'), handle = getString(edge, field); if (source && handle) handles[source] = handle }
        settings[key] = handles
      }
    }
    const pos = asDict(row.position) ?? asDict(row.positionAbsolute)
    return [{ ...row, id, type, settings, depends_on: deps, when: row.when ?? 'always', position: { x: getNumber(pos, 'x') ?? 80 + index % 4 * 300, y: getNumber(pos, 'y') ?? 80 + Math.floor(index / 4) * 250 } } as WorkflowNode]
  })
  for (let i = 0; i < queue.length && i < 60; i++) {
    let item = queue[i]
    if (typeof item === 'string') { try { item = JSON.parse(item) } catch { continue } }
    if (seen.has(item)) continue
    seen.add(item)
    const obj = asDict(item)
    if (!obj) continue
    const raw = asArray(obj.nodes) ?? asArray(obj.flowNodes) ?? asArray(obj.workflowNodes) ?? asArray(obj.canvasNodes)
    if (raw?.length) return { nodes: parseNodes(raw, asArray(obj.edges) ?? asArray(obj.flowEdges) ?? asArray(obj.connections) ?? []), fallback: false }
    for (const key of ['workflow_snapshot','definition_snapshot','snapshot','workflow_json','definition_json','graph_json','workflow','definition','graph','flow','canvas','data']) if (obj[key] != null) queue.push(obj[key])
  }
  const raw = asArray(explicitNodes)
  return { nodes: raw?.length ? parseNodes(raw, asArray(explicitEdges) ?? []) : current, fallback: true }
}

export function WorkflowRuns({
  studio,
  nodes,
  edges,
}: {
  studio: WorkflowStudioState
  nodes?: unknown
  edges?: unknown
}) {
  const { run, runs, chooseRun, cancel, retry, skipWaitingInput, working, applyCutPlan, downloadVideo, fetchArtifact } = studio
  const { autoRefresh, setAutoRefresh, getRunDetails } = studio
  const [filter, setFilter] = useState<RunFilter>('all')
  const [filtersOpen, setFiltersOpen] = useState(false)
  const filterRef = useRef<HTMLDivElement>(null)
  const filterButton = useRef<HTMLButtonElement>(null)
  const backButton = useRef<HTMLButtonElement>(null)
  const lastRow = useRef<HTMLButtonElement>(null)
  const [zoom, setZoom] = useState(0.7)
  const graphControls = useRef<{ fitView: () => unknown; zoomIn: () => unknown; zoomOut: () => unknown } | null>(null)
  const [selectedNode, setSelectedNode] = useState<string | null>(null)
  const [audioPanelOpen, setAudioPanelOpen] = useState(false)
  const [browserPanelOpen, setBrowserPanelOpen] = useState(false)
  const [previewRunId, setPreviewRunId] = useState<number | null>(null)
  const [previewDetails, setPreviewDetails] = useState<WorkflowRun | null>(null)
  const [splitView, setSplitView] = useState(() => window.matchMedia('(min-width: 48rem)').matches)

  useEffect(() => {
    const query = window.matchMedia('(min-width: 48rem)')
    const update = () => setSplitView(query.matches)
    query.addEventListener('change', update)
    return () => query.removeEventListener('change', update)
  }, [])

  useEffect(() => {
    if (!filtersOpen) return
    const close = (event: Event) => {
      if (!filterRef.current?.contains(event.target as Node)) setFiltersOpen(false)
    }
    const escape = (event: KeyboardEvent) => {
      if (event.key !== 'Escape') return
      setFiltersOpen(false)
      filterButton.current?.focus()
    }
    document.addEventListener('pointerdown', close)
    document.addEventListener('focusin', close)
    document.addEventListener('keydown', escape)
    return () => {
      document.removeEventListener('pointerdown', close)
      document.removeEventListener('focusin', close)
      document.removeEventListener('keydown', escape)
    }
  }, [filtersOpen])

  useEffect(() => {
    setPreviewRunId(null)
    setFilter('all')
  }, [studio.activeId])

  // Only opening a run in the editor changes the active canvas execution.
  const { hasRuns, visibleRuns, preview } = selectRunHistory(runs, studio.activeId, run, previewRunId, filter)
  const showingDetails = previewRunId !== null && previewRunId === preview?.id
  // A hidden React Flow canvas would measure a zero-width container on phones.
  const detailRunId = splitView || showingDetails ? preview?.id ?? null : null
  useEffect(() => {
    if (showingDetails) backButton.current?.focus()
  }, [showingDetails])

  useEffect(() => {
    setSelectedNode(null)
    setAudioPanelOpen(false)
    setBrowserPanelOpen(false)
    setPreviewDetails(null)
    if (detailRunId === null) return
    let active = true
    void getRunDetails(detailRunId)
      .then(detail => {
        if (active && detail.id === detailRunId && detail.workflow_id === studio.activeId) setPreviewDetails(detail)
      })
      .catch(() => undefined)
    return () => { active = false }
  }, [detailRunId, getRunDetails, studio.activeId])

  const previewRun = useMemo(() => {
    if (!preview || detailRunId === null) return null
    const latest = run?.id === preview.id ? run : preview
    if (previewDetails?.id !== preview.id) return latest
    return { ...previewDetails, ...latest, results: latest.results ?? previewDetails.results }
  }, [previewDetails, preview, run, detailRunId])
  const isActivePreview = Boolean(run && previewRun && run.id === previewRun.id)
  const previewResults = asDict(asDict(previewRun)?.results) ?? {}

  const graph = useMemo(() => previewRun
    ? readExecutionNodes(previewRun, studio.nodes, nodes, edges)
    : { nodes: [], fallback: false }, [previewRun, studio.nodes, nodes, edges])
  const presentation = useMemo(() => buildWorkflowPresentation({ nodes: graph.nodes, catalog: studio.catalog, sources: studio.sources, run: previewRun, selectedId: selectedNode }), [graph.nodes, studio.catalog, studio.sources, previewRun, selectedNode])
  const graphNodes = useMemo(() => new Map(presentation.map(node => [node.id, node.data])), [presentation])
  const graphEdges = useMemo(() => buildWorkflowEdges(graph.nodes, presentation, graph.nodes.flatMap(node => node.depends_on.map(source => ({ id: `${source}:${node.id}`, source, target: node.id })))), [graph.nodes, presentation])
  const graphKey = `${previewRun?.id ?? 'none'}:${graph.fallback}:${graph.nodes.map(node => `${node.id}:${node.position?.x}:${node.position?.y}`).join('|')}`
  const selectedInfo = selectedNode ? previewResults?.[selectedNode] : null
  const selectedDetails = asDict(selectedInfo)
  const [healthArtifact, setHealthArtifact] = useState<Dict | null>(null)
  const nodeHealth: WorkflowRunNodeHealth = selectedDetails ?? {}
  const partialOnSummary = nodeHealth.partial_result === true ||
    (nodeHealth.failed_item_count ?? 0) > 0 ||
    ['partial', 'invalid', 'limit_reached'].includes(nodeHealth.result_status ?? '')
  useEffect(() => {
    if (!selectedNode || !previewRun?.id || !partialOnSummary || !selectedDetails?.artifact) {
      setHealthArtifact(null)
      return
    }
    let alive = true
    setHealthArtifact(null)
    void api<Dict>(`/workflows/${studio.projectId}/runs/${previewRun.id}/artifacts/${selectedNode}`)
      .then(payload => { if (alive) setHealthArtifact(payload) })
      .catch(() => { if (alive) setHealthArtifact(null) })
    return () => { alive = false }
  }, [selectedNode, previewRun?.id, partialOnSummary, selectedDetails?.artifact, studio.projectId])
  const itemPayload = healthArtifact ?? asDict(selectedDetails?.result) ?? {}
  const failedRaw = Array.isArray(itemPayload.failed_items) ? itemPayload.failed_items
    : Array.isArray(itemPayload.failed_voiceovers) ? itemPayload.failed_voiceovers
      : Array.isArray(selectedDetails?.failed_items) ? selectedDetails.failed_items : []
  const failedItems = failedRaw.filter((value): value is { id?: string; index?: number; error?: string; instance_id?: string } =>
    value !== null && typeof value === 'object' && !Array.isArray(value))
  const selectedHealth = nodeHealth
  const showItemHealth = selectedHealth.partial_result === true ||
    (selectedHealth.failed_item_count ?? 0) > 0 || failedItems.length > 0 ||
    ['partial', 'invalid', 'limit_reached'].includes(selectedHealth.result_status ?? '')

  const progress = Math.max(0, Math.min(100, previewRun?.progress ?? 0))
  const adjustZoom = (factor: number) => { if (factor > 1) void graphControls.current?.zoomIn(); else void graphControls.current?.zoomOut() }
  const fitGraph = () => { void graphControls.current?.fitView() }

  const refreshControl = (
    <label className="inline-flex cursor-pointer items-center gap-2 text-sm">
      <input type="checkbox" checked={autoRefresh} onChange={event => setAutoRefresh(event.target.checked)} className="h-4 w-4 cursor-pointer accent-violet-600" />
      Auto refresh
    </label>
  )

  if (!hasRuns) {
    return (
      <section className="flex min-h-0 min-w-0 flex-1 flex-col bg-white text-[#242424] dark:bg-[#191919] dark:text-[#ededed]">
        <header className="flex flex-wrap items-center justify-between gap-3 border-b border-[#ebebeb] px-5 py-4 dark:border-[#393939]">
          <h2 className="text-xl font-medium tracking-tight">Executions</h2>
          {refreshControl}
        </header>
        <div className="flex flex-1 flex-col items-center justify-center overflow-auto p-6 text-center">
          <div className="mb-4 rounded-2xl bg-violet-50 p-4 text-violet-600 dark:bg-violet-500/15 dark:text-violet-300">
            <History size={28} aria-hidden="true" />
          </div>
          <h3 className="text-lg font-medium">No executions yet</h3>
          <p className="mt-2 max-w-sm text-sm leading-6 text-neutral-600 dark:text-neutral-400">
            Run this workflow to see its progress, duration and results here.
          </p>
        </div>
      </section>
    )
  }

  return (
    <section className="flex h-full min-h-0 min-w-0 w-full flex-1 overflow-hidden bg-white text-[#242424] dark:bg-[#191919] dark:text-[#ededed]">
      <aside className={`${showingDetails ? 'hidden' : 'flex'} h-full min-h-0 w-full shrink-0 flex-col border-r border-neutral-200 bg-white md:flex md:w-[290px] lg:w-[335px] 2xl:w-[390px] dark:border-neutral-700 dark:bg-[#202020]`}>
        <div className="shrink-0 px-4 pb-3 pt-4">
          <div className="flex items-center justify-between gap-3">
            <h2 className="text-xl font-semibold tracking-tight">Executions</h2>
            {refreshControl}
          </div>
          <div ref={filterRef} className="relative mt-4">
            <button ref={filterButton} type="button" aria-label="Filter executions" aria-expanded={filtersOpen}
              onClick={() => setFiltersOpen(value => !value)}
              className="flex h-10 w-full items-center gap-2 rounded-xl border border-neutral-200 px-3 text-sm font-medium hover:bg-neutral-50 dark:border-neutral-700 dark:hover:bg-neutral-800">
              <Filter size={15} className="text-violet-600 dark:text-violet-300" />
              {filters.find(item => item.value === filter)?.label}
              <span className="ml-auto text-xs tabular-nums text-neutral-500 dark:text-neutral-400">{visibleRuns.length}</span>
              <ChevronDown size={15} />
            </button>
            {filtersOpen && (
              <div className="absolute inset-x-0 top-11 z-30 max-h-[calc(100dvh-215px)] overflow-y-auto rounded-xl border border-neutral-200 bg-white p-1.5 shadow-xl dark:border-neutral-700 dark:bg-[#292929]">
                {filters.map(option => (
                  <button key={option.value} type="button" aria-pressed={filter === option.value}
                    onClick={() => { setPreviewRunId(null); setFilter(option.value); setFiltersOpen(false); filterButton.current?.focus() }}
                    className="flex w-full items-center justify-between rounded-lg px-3 py-2 text-left text-sm hover:bg-neutral-100 dark:hover:bg-neutral-700">
                    {option.label} {filter === option.value && <Check size={15} />}
                  </button>
                ))}
              </div>
            )}
          </div>
        </div>
        <div className="min-h-0 flex-1 space-y-2 overflow-y-auto px-4 pb-6">
          {visibleRuns.length === 0 ? (
            <div className="py-12 text-center text-sm text-neutral-600 dark:text-neutral-400">
              No executions match this filter.
              <button type="button" className="mx-auto mt-2 block font-medium text-violet-700 hover:underline dark:text-violet-300"
                onClick={() => { setFilter('all'); filterButton.current?.focus() }}>Clear filter</button>
            </div>
          ) : visibleRuns.map(item => {
            const active = preview?.id === item.id
            const duration = getDuration(item)
            const state = item.state.toLowerCase()
            const { Icon, color } = statusStyles[runStatus(state)]
            return (
              <button type="button" key={item.id} aria-current={active ? 'true' : undefined}
                onClick={event => { lastRow.current = event.currentTarget; setPreviewRunId(item.id) }}
                className={`flex w-full items-center gap-3 rounded-xl border px-3 py-3 text-left transition-colors ${active ? 'border-violet-200 bg-violet-50/70 dark:border-violet-700 dark:bg-violet-950/40' : 'border-neutral-200 hover:bg-neutral-50 dark:border-neutral-700 dark:hover:bg-neutral-800'}`}>
                <Icon size={18} className={`shrink-0 ${color}`} aria-hidden="true" />
                <span className="min-w-0 flex-1">
                  <span className="flex items-baseline justify-between gap-2">
                    <span className="truncate text-sm font-medium">{formatDate(item)}</span>
                    <span className="text-xs tabular-nums text-neutral-500 dark:text-neutral-400">#{item.id}</span>
                  </span>
                  <span className="mt-1 block text-xs">
                    <span className={`font-medium ${color}`}>{stateLabel(state)}</span>
                    {duration && <span className="text-neutral-500 dark:text-neutral-400"> · {duration}</span>}
                  </span>
                </span>
                <ChevronRight size={16} className="text-neutral-400 md:hidden" aria-hidden="true" />
              </button>
            )
          })}
        </div>
      </aside>

      {!previewRun ? (
        <div className="hidden flex-1 place-items-center text-sm text-neutral-600 md:grid dark:text-neutral-400">
          Change the filter to see execution details.
        </div>
      ) : (
        <div className={`${showingDetails ? 'flex' : 'hidden'} min-h-0 min-w-0 flex-1 flex-col overflow-y-auto md:flex`}>
          <button type="button" ref={backButton}
            onClick={() => {
              setPreviewRunId(null)
              requestAnimationFrame(() => lastRow.current?.focus())
            }}
            className="inline-flex shrink-0 items-center gap-2 self-start px-4 pt-3 text-sm font-medium text-violet-700 md:hidden dark:text-violet-300">
            <ArrowLeft size={16} /> All executions
          </button>
          <header className="flex shrink-0 flex-wrap items-center justify-between gap-3 border-b border-neutral-200 bg-white px-4 py-3 sm:px-6 dark:border-neutral-700 dark:bg-[#202020]">
            <div className="min-w-0 max-md:w-full">
              <h3 className="truncate text-lg font-semibold tracking-tight">{formatDate(previewRun)}</h3>
              <p className="mt-1 flex flex-wrap gap-x-2 text-sm text-neutral-600 dark:text-neutral-300">
                <span className={`font-medium ${statusStyles[runStatus(previewRun.state)].color}`}>{stateLabel(previewRun.state)}</span>
                <span>#{previewRun.id}</span>
                {getDuration(previewRun) && <span>{getDuration(previewRun)}</span>}
                {getOutputSize(previewRun) && <span>{getOutputSize(previewRun)}</span>}
                {Object.values(previewResults).some(value => asDict(value)?.partial_result === true) &&
                  <span className="text-amber-700 dark:text-amber-300">Partial node results</span>}
              </p>
              {previewRun.error && <p role="status" className="mt-2 max-h-24 max-w-lg overflow-y-auto break-words text-xs text-red-700 dark:text-red-300">{previewRun.error}</p>}
              {['queued', 'running', 'waiting_input', 'cancelling'].includes(previewRun.state) && (
                <div className="mt-2 max-w-[420px]">
                  <div className="flex justify-between gap-3 text-xs text-neutral-600 dark:text-neutral-400">
                    <span className="truncate">{previewRun.current_node || 'Workflow progress'}</span>
                    <span className="font-semibold tabular-nums">{Math.round(progress)}%</span>
                  </div>
                  <div role="progressbar" aria-label="Workflow progress" aria-valuenow={progress}
                    className="mt-1 h-1.5 overflow-hidden rounded-full bg-neutral-100 dark:bg-neutral-700">
                    <div className="h-full rounded-full bg-violet-600" style={{ width: `${progress}%` }} />
                  </div>
                </div>
              )}
            </div>
            <div className="flex flex-wrap items-center gap-2">
              {previewRun && <button type="button" onClick={() => { setBrowserPanelOpen(value => !value); setAudioPanelOpen(false) }}
                aria-expanded={browserPanelOpen} title="Watch browser screenshots captured while this execution runs"
                className={`inline-flex h-10 items-center gap-2 rounded-full border px-3 text-xs font-medium transition ${browserPanelOpen ? 'border-violet-300 bg-violet-50 text-violet-800' : 'border-[#dfdfdf] bg-white hover:bg-[#f7f7f7] dark:border-[#484848] dark:bg-[#262626] dark:text-[#ddd]'}`}>
                <MonitorPlay size={16} /> Browser Live
              </button>}
              {previewRun && <button type="button" onClick={() => { setAudioPanelOpen(value => !value); setBrowserPanelOpen(false) }}
                aria-expanded={audioPanelOpen} title="Listen to audio generated in this run"
                className={`inline-flex h-10 items-center gap-2 rounded-full border px-3 text-xs font-medium transition ${audioPanelOpen ? 'border-violet-300 bg-violet-50 text-violet-800' : 'border-[#dfdfdf] bg-white hover:bg-[#f7f7f7] dark:border-[#484848] dark:bg-[#262626] dark:text-[#ddd]'}`}>
                <AudioLines size={16} /> Audio Previews
              </button>}
              {!isActivePreview && (
                <button type="button" onClick={() => chooseRun(previewRun)} disabled={working}
                  className="h-10 rounded-full border border-violet-200 bg-violet-50 px-3 text-xs font-medium text-violet-700 hover:bg-violet-100 disabled:opacity-50 dark:border-violet-700 dark:bg-violet-950 dark:text-violet-200">
                  Open in editor
                </button>
              )}
              {isActivePreview && ['failed', 'cancelled'].includes(previewRun.state) && (
                <button type="button" aria-label="Retry execution" onClick={() => void retry()} disabled={working}
                  className="flex h-10 items-center gap-2 rounded-full border border-neutral-200 px-3 text-xs font-medium hover:bg-neutral-50 disabled:opacity-40 dark:border-neutral-700 dark:hover:bg-neutral-800">
                  <RotateCcw size={16} /> Retry
                </button>
              )}
            </div>
          </header>

          <div className="relative min-h-[218px] flex-1 overflow-hidden bg-white dark:bg-[#191919]">
            {graph.nodes.length ? (
              <>
                <WorkflowExecutionCanvas key={graphKey} nodes={graph.nodes} presentation={presentation} edges={graphEdges}
                  onInit={instance => { graphControls.current = instance; setZoom(instance.getZoom()) }}
                  onZoom={setZoom} onSelect={setSelectedNode} />
                {graph.fallback && <div className="pointer-events-none absolute left-4 top-4 z-10 rounded-lg border border-amber-200 bg-amber-50 px-3 py-2 text-xs text-amber-800">Historical graph unavailable · showing current workflow layout</div>}
              </>
            ) : (
              <div className="absolute inset-0 flex items-center justify-center px-8 text-center">
                <div className="max-w-md rounded-xl border border-[#dedede] bg-white/95 p-6 shadow-sm dark:border-[#444] dark:bg-[#242424]">
                  <AlertCircle size={24} className="mx-auto mb-3 text-[#888]" />
                  <p className="text-sm font-medium">Workflow graph not available</p>
                  <p className="mt-2 text-sm leading-5 text-neutral-600 dark:text-neutral-400">There is no saved layout for this execution. Select another execution or return to the editor.</p>
                </div>
              </div>
            )}

            {browserPanelOpen && previewRun && <div data-flow-node className="absolute bottom-3 right-3 z-30 flex h-[min(650px,calc(100%-24px))] w-[min(860px,calc(100%-24px))] min-w-0 flex-col overflow-hidden rounded-2xl border border-[#dedede] bg-white shadow-2xl dark:border-[#444] dark:bg-[#242424]">
              <div className="flex shrink-0 items-center justify-between border-b border-[#eee] px-3 py-2 dark:border-[#444]">
                <span className="text-[11px] font-medium text-[#555] dark:text-[#aaa]">Run #{previewRun.id} · Browser preview</span>
                <button type="button" onClick={() => setBrowserPanelOpen(false)} aria-label="Close browser preview" className="rounded-md p-1 hover:bg-[#f2f2f2] dark:hover:bg-[#333]"><X size={16} /></button>
              </div>
              <WorkflowBrowserPreview projectId={studio.projectId} runId={previewRun.id} runState={previewRun.state} currentNode={previewRun.current_node} />
            </div>}

            {audioPanelOpen && previewRun && <div data-flow-node className="absolute bottom-3 right-3 z-30 flex h-[min(490px,calc(100%-24px))] w-[min(390px,calc(100%-24px))] min-w-0 flex-col overflow-hidden rounded-2xl border border-[#dedede] bg-white shadow-2xl dark:border-[#444] dark:bg-[#242424]">
              <div className="flex shrink-0 items-center justify-between border-b border-[#eee] px-3 py-2 dark:border-[#444]">
                <span className="text-[11px] font-medium text-[#555] dark:text-[#aaa]">Run #{previewRun.id}</span>
                <button type="button" onClick={() => setAudioPanelOpen(false)} aria-label="Close audio previews" title="Close audio previews" className="rounded-md p-1 hover:bg-[#f2f2f2] dark:hover:bg-[#333]"><X size={16} /></button>
              </div>
              <WorkflowAudioPreview projectId={studio.projectId} runId={previewRun.id} />
            </div>}

            {/* Node information is hidden until a node is clicked. */}
            {selectedNode && (
              <div data-flow-node className="absolute right-3 top-3 z-10 max-h-[calc(100%-24px)] w-[280px] max-w-[calc(100%-24px)] overflow-auto rounded-xl border border-[#ddd] bg-white p-4 shadow-xl dark:border-neutral-700 dark:bg-neutral-900">
                <div className="flex items-center justify-between gap-2">
                  <strong className="truncate text-sm">{graphNodes.get(selectedNode)?.label ?? selectedNode}</strong>
                  <button type="button" aria-label="Close node details" className="rounded p-1 hover:bg-[#f2f2f2] dark:hover:bg-neutral-700" onClick={() => setSelectedNode(null)}><X size={16} /></button>
                </div>
                <p className="mt-2 text-xs text-[#777]">{getString(selectedDetails, 'state', 'status') || 'No detailed result available for this execution'}</p>

                {previewRun && (
                  <NodeProgress
                    run={previewRun}
                    nodeId={selectedNode}
                    label={graphNodes.get(selectedNode)?.label ?? selectedNode}
                    variant="compact"
                    className="mt-3"
                  />
                )}

                {showItemHealth && <div className="mt-3"><WorkflowRunItemHealth health={selectedHealth} failedItems={failedItems} /></div>}
                {getString(selectedDetails, 'error') && <p className="mt-2 break-words text-xs text-red-600">{getString(selectedDetails, 'error')}</p>}
                {selectedDetails && <pre className="mt-3 max-h-[min(45vh,350px)] overflow-auto rounded-lg bg-[#f5f5f5] p-3 text-[11px] leading-5 text-[#333]">{JSON.stringify(selectedDetails, null, 2)}</pre>}
                {!selectedDetails && <p className="mt-3 text-xs leading-5 text-[#777]">You can inspect the workflow without activating it. Detailed node results require a saved execution payload.</p>}
                {Boolean(selectedDetails?.artifact) && <button type="button" disabled={!isActivePreview || working} title={!isActivePreview ? 'Open this execution in the editor first' : 'Download JSON artifact'} onClick={() => void fetchArtifact(selectedNode)} className="mt-3 inline-flex items-center gap-2 rounded-lg border border-[#ddd] px-3 py-2 text-xs font-medium hover:bg-[#f6f6f6] disabled:cursor-not-allowed disabled:opacity-50"><Download size={14} /> Download JSON</button>}
              </div>
            )}

            <div data-flow-node className="absolute bottom-4 left-4 flex items-center gap-1 rounded-full border border-neutral-200 bg-white p-1.5 shadow-sm dark:border-neutral-700 dark:bg-neutral-800">
              <button type="button" aria-label="Fit workflow to screen" title="Fit to screen" onClick={fitGraph} className="flex h-8 w-9 items-center justify-center rounded-full hover:bg-[#f2f2f2] dark:hover:bg-neutral-700"><Maximize size={21} strokeWidth={1.9} /></button>
              <button type="button" aria-label="Zoom in" title="Zoom in" onClick={() => adjustZoom(1.2)} className="flex h-8 w-9 items-center justify-center rounded-full hover:bg-[#f2f2f2] dark:hover:bg-neutral-700"><ZoomIn size={22} strokeWidth={1.9} /></button>
              <button type="button" aria-label="Zoom out" title="Zoom out" onClick={() => adjustZoom(1 / 1.2)} className="flex h-8 w-9 items-center justify-center rounded-full hover:bg-[#f2f2f2] dark:hover:bg-neutral-700"><ZoomOut size={22} strokeWidth={1.9} /></button>
              <span className="min-w-[42px] text-center text-xs tabular-nums text-neutral-600 dark:text-neutral-300">{Math.round(zoom * 100)}%</span>
            </div>

          </div>

          {(['queued', 'running', 'waiting_input'].includes(previewRun.state) || (previewRun.state === 'completed' && isActivePreview)) && (
            <div className="flex shrink-0 flex-wrap items-center justify-end gap-2 border-t border-[#e7e7e7] bg-white px-3 py-2 sm:px-5 dark:border-[#393939] dark:bg-[#202020]">
              {['queued', 'running', 'waiting_input'].includes(previewRun.state) && <button type="button" onClick={() => void cancel(previewRun.id)} className="rounded-lg border px-3 py-1.5 text-xs hover:bg-[#f7f7f7]">Cancel execution</button>}
              {previewRun.state === 'waiting_input' && <button type="button" onClick={() => void skipWaitingInput(previewRun.id)} className="rounded-lg border border-violet-300 px-3 py-1.5 text-xs text-violet-700 hover:bg-violet-50">Skip pending input</button>}
              {previewRun.state === 'completed' && <>
                <button type="button" disabled={working} title="Apply Cut Plan to Timeline" onClick={() => void applyCutPlan()} className="inline-flex items-center gap-1.5 rounded-lg border px-3 py-1.5 text-xs hover:bg-[#f7f7f7]"><Scissors size={14} /> Apply Cut Plan</button>
                <button type="button" disabled={working} title="Download rendered video" onClick={() => void downloadVideo()} className="inline-flex items-center gap-1.5 rounded-lg border px-3 py-1.5 text-xs hover:bg-[#f7f7f7]"><Download size={14} /> Rendered video</button>
              </>}
            </div>
          )}
        </div>
      )}
    </section>
  )
}

import {
  useCallback, useEffect, useMemo, useRef, useState,
  type ChangeEvent, type Dispatch, type DragEvent, type SetStateAction,
} from 'react'
import type { Connection, Edge, ReactFlowInstance } from '@xyflow/react'
import { api } from '../../lib/api'
import { probeMediaDuration } from '../../lib/media'
import { useEditor } from '../../stores/editorStore'
import { mediaName } from '../editor/library/mediaLibraryUtils'
import type {
  WorkflowCatalogItem, WorkflowDefinition, WorkflowNode, WorkflowRun,
  WorkflowEditHistory, WorkflowSource, WorkflowTemplate, WorkflowVersion,
} from './workflowTypes'
import type { StudioFlowNode } from './canvas/WorkflowNodeCard'
import { liveWorkflowRun } from './runs/runHistory'
import { useWorkflowRealtime } from './useWorkflowRealtime'
import { clone, defaultRetryLimit, errorMessage, preferredNode, uid } from './workflowUtils'
import type { DteSchema } from './types/dteContracts'
import { previewTypedLink } from './types/workflowConnectionTypes'
import {
  fetchWorkflowTypeCatalog, checkWorkflowTypeConnection,
  type WorkflowTypeCatalogResponse, type WorkflowTypeStatus,
} from './types/workflowLiveTypeRegistry'

export type TypeLinkDecision = {
  allowed: boolean
  status: WorkflowTypeStatus
  issues: string[]
  message: string
}

const asContract = (value: unknown): DteSchema | undefined =>
  value && typeof value === 'object' && !Array.isArray(value) && Object.keys(value).length
    ? value as DteSchema : undefined

import type { WorkflowBackTarget } from './workflowNavigation'

export type WorkflowStudioProps = {
  projectId: number
  initialWorkflowId?: number | null
  initialName?: string
  initialNodes?: WorkflowNode[]
  onSaved?: (workflow: WorkflowDefinition) => void | Promise<void>
  onClose: () => void
  backTarget?: WorkflowBackTarget
}

type Mode = 'nodes' | 'runs'

type PendingFormExecution = {
  nodeId: string
  targetNodeId?: string
  settings: Record<string, unknown>
}

type FormValues = Record<string, unknown>


type StepDisplayBaseline = {
  stepRunId: number
  targetNodeId: string
  upstreamNodeIds: string[]
  run: WorkflowRun
}

const workflowSnapshot = (name: string, nodes: WorkflowNode[]) =>
  JSON.stringify({ name: name.trim(), nodes })

const sameNodes = (left: WorkflowNode[], right: WorkflowNode[]) =>
  JSON.stringify(left) === JSON.stringify(right)

const nodeLabel = (node: WorkflowNode | undefined) =>
  String(
    node?.settings?.__cliptora_ui_label ??
    node?.settings?.label ??
    node?.id ??
    'node',
  )

const describeNodeChange = (
  previous: WorkflowNode[],
  next: WorkflowNode[],
) => {
  const previousById = new Map(previous.map(node => [node.id, node]))
  const nextById = new Map(next.map(node => [node.id, node]))
  const added = next.filter(node => !previousById.has(node.id))
  const removed = previous.filter(node => !nextById.has(node.id))

  if (added.length === 1 && removed.length === 0) {
    return `Added ${nodeLabel(added[0])}`
  }

  if (removed.length === 1 && added.length === 0) {
    return `Removed ${nodeLabel(removed[0])}`
  }

  const changed = next.filter(node => {
    const before = previousById.get(node.id)
    return before && JSON.stringify(before) !== JSON.stringify(node)
  })

  if (changed.length === 1 && added.length === 0 && removed.length === 0) {
    const node = changed[0]
    const before = previousById.get(node.id)

    if (JSON.stringify(before?.depends_on) !== JSON.stringify(node.depends_on)) {
      return `Changed connections for ${nodeLabel(node)}`
    }

    if (JSON.stringify(before?.position) !== JSON.stringify(node.position)) {
      return `Moved ${nodeLabel(node)}`
    }

    return `Updated ${nodeLabel(node)}`
  }

  const count = added.length + removed.length + changed.length
  return count > 1
    ? `Updated workflow (${count} changes)`
    : 'Updated workflow'
}

const selectedRunKey = (projectId: number, workflowId: number) =>
  `cliptora.workflow.selected-run.${projectId}.${workflowId}`

const savedRunId = (projectId: number, workflowId: number): number | null => {
  try {
    const value = Number(window.localStorage.getItem(selectedRunKey(projectId, workflowId)))
    return Number.isSafeInteger(value) && value > 0 ? value : null
  } catch {
    return null
  }
}

const workflowIdOfRun = (item: WorkflowRun): number | null => {
  const id = (item as WorkflowRun & { workflow_id?: unknown }).workflow_id
  return typeof id === 'number' && Number.isInteger(id) ? id : null
}

const upstreamNodeIds = (
  nodes: WorkflowNode[],
  targetNodeId: string,
): string[] => {
  const byId = new Map(nodes.map(node => [node.id, node]))
  const found = new Set<string>()
  const pending = [...(byId.get(targetNodeId)?.depends_on ?? [])]

  while (pending.length) {
    const nodeId = pending.pop()
    if (!nodeId || found.has(nodeId)) continue

    found.add(nodeId)
    pending.push(...(byId.get(nodeId)?.depends_on ?? []))
  }

  return [...found]
}

/**
 * Run summaries are diagnostics, not the JSON output.
 * A field like retry_count or failed_item_count must never be
 * interpreted as the number of output items.
 */
type OutputPresentation = {
  count: number | null
  shape: 'Single' | 'List' | 'Empty' | 'Unknown'
  execution: 'Batch' | 'Loop' | 'Stream' | null
  executionTotal: number | null
}

const recordOf = (value: unknown): Record<string, unknown> | null =>
  value !== null && typeof value === 'object' && !Array.isArray(value)
    ? value as Record<string, unknown>
    : null

const nonnegativeInt = (value: unknown): number | null =>
  typeof value === 'number' && Number.isSafeInteger(value) && value >= 0
    ? value
    : null

function countInlineOutput(value: unknown): number {
  if (value === undefined || value === null) return 0
  if (Array.isArray(value)) return value.length

  const object = recordOf(value)
  if (!object) return 1

  for (const key of ['items', 'data', 'rows']) {
    if (Array.isArray(object[key])) return object[key].length
  }

  return 1
}

function explicitOutputCount(result: unknown): number | null {
  const row = recordOf(result)
  if (!row) return null

  for (const key of [
    'output_item_count',
    'output_items_count',
    'output_count',
    'result_item_count',
  ]) {
    const value = nonnegativeInt(row[key])
    if (value !== null) return value
  }

  for (const key of ['output', 'result', 'data']) {
    if (Object.prototype.hasOwnProperty.call(row, key)) {
      return countInlineOutput(row[key])
    }
  }

  return null
}

function outputPresentation(
  result: unknown,
  nodeType: string,
  artifactCount: number | null,
): OutputPresentation {
  const row = recordOf(result)
  const telemetry = recordOf(row?.item_execution_live)

  const modeName = String(
    telemetry?.mode ?? row?.execution_mode ?? row?.processing_mode ?? '',
  ).toLowerCase()

  const execution: OutputPresentation['execution'] =
    /batch/.test(modeName) || nodeType === 'ai.batch'
      ? 'Batch'
      : /loop|iteration|for_?each|per_?item/.test(modeName) ||
        /(?:^|[._])loop(?:$|[._])/.test(nodeType)
        ? 'Loop'
        : /stream/.test(modeName)
          ? 'Stream'
          : null

  const executionTotal =
    execution === 'Batch'
      ? nonnegativeInt(row?.batch_count ?? telemetry?.batch_total)
      : execution === 'Loop'
        ? nonnegativeInt(telemetry?.total)
        : null

  const fromRun = explicitOutputCount(result)
  const count = fromRun !== null ? fromRun : artifactCount

  const shape: OutputPresentation['shape'] =
    count === null
      ? 'Unknown'
      : count === 0
        ? 'Empty'
        : count === 1
          ? 'Single'
          : 'List'

  return {
    count,
    shape,
    execution,
    executionTotal,
  }
}

const VIDEO_SOURCE_TYPES = new Set([
  'core.video_source',
  'media.probe',
  'audio.extract',
  'video.render',
])

const sourceIdFromNodes = (nodes: WorkflowNode[]): number | null => {
  for (const type of VIDEO_SOURCE_TYPES) {
    for (const node of nodes) {
      if (node.type !== type) continue

      const value = node.settings.source_id

      if (
        typeof value === 'number' &&
        Number.isInteger(value) &&
        value > 0
      ) {
        return value
      }
    }
  }

  return null
}

/** Shared presentation adapter for the editor and historical executions. */
export function buildWorkflowPresentation({ nodes, catalog, sources, run, selectedId, displayedResults = run?.results ?? {}, displayedResultRunId = () => run?.id ?? 0, artifactItemCounts = {}, failedStepNodeId }: {
  nodes: WorkflowNode[]
  catalog: WorkflowCatalogItem[]
  sources: WorkflowSource[]
  run: WorkflowRun | null
  selectedId: string | null
  displayedResults?: WorkflowRun['results']
  displayedResultRunId?: (nodeId: string) => number
  artifactItemCounts?: Record<string, number | null>
  failedStepNodeId?: string
}): StudioFlowNode[] {
  return nodes.map((node, index) => {
        const result = displayedResults[node.id]

        const status: StudioFlowNode['data']['status'] =
          result?.state === 'completed'
            ? 'done'
            : result?.state === 'failed' ||
              (run?.state === 'failed' &&
                (
                  run.current_node === node.id ||
                  (
                    failedStepNodeId === node.id
                  )
                ))
              ? 'failed'
              : run?.state === 'running' &&
                run.current_node === node.id
                ? 'running'
                : 'waiting'

        const resultRunId = displayedResultRunId(node.id)
        const key = resultRunId ? `${resultRunId}:${node.id}` : ''
        const artifactCount = artifactItemCounts[key] ?? null

        const output = outputPresentation(
          result,
          node.type,
          artifactCount,
        )

        const count = output.count

        const executionLabel = output.execution
          ? `${output.execution}${
              output.executionTotal !== null
                ? ` (${output.executionTotal})`
                : ''
            }`
          : null

        const outputMode = executionLabel
          ? `${output.shape} · ${executionLabel}`
          : output.shape

        const customLabel =
          typeof node.settings.__cliptora_ui_label === 'string' &&
          node.settings.__cliptora_ui_label.trim()
            ? node.settings.__cliptora_ui_label
            : catalog.find(item => item.type === node.type)?.label ??
              node.type

        const subtitle =
          node.type === 'core.video_source'
            ? sources.find(
                item => item.id === node.settings.source_id,
              )?.filename ?? 'Select a video'
            : node.type === 'pickle.load' && typeof node.settings.platform === 'string' && node.settings.platform.trim()
              ? node.settings.platform.trim()
            : node.type === 'browser.commands' && Array.isArray(node.settings.actions)
              ? `${node.settings.actions.length} action${node.settings.actions.length === 1 ? '' : 's'}`
            : node.type === 'browser.live_preview'
              ? 'Managed pages'
            : node.type === 'browser.error_handler'
              ? `${Number(node.settings.retries ?? 0)} retr${Number(node.settings.retries ?? 0) === 1 ? 'y' : 'ies'}`
            : node.depends_on.length
              ? `${node.depends_on.length} connected input${
                  node.depends_on.length === 1 ? '' : 's'
                }`
              : 'Start workflow here'

        const meta =
          result?.state === 'completed'
            ? count !== null
              ? `${count} ${count === 1 ? 'item' : 'items'}`
              : 'Result ready'
            : node.when === 'always'
              ? 'Ready'
              : `If ${node.when}`

        const browserProvider = (
          node.type === 'browser.playwright' ||
          node.type === 'browser.extension'
        ) ? (() => {
          const connected = node.depends_on
            .map(id => nodes.find(item => item.id === id))
            .filter((item): item is WorkflowNode => Boolean(item))
          const connectedActions = connected.flatMap(item =>
            item.type === 'browser.commands' && Array.isArray(item.settings.actions)
              ? item.settings.actions as Array<Record<string, unknown>>
              : [],
          )
          const ownActions = Array.isArray(node.settings.actions)
            ? node.settings.actions as Array<Record<string, unknown>>
            : []
          const actions = [...ownActions, ...connectedActions]
          const openedTabs = actions.filter(action => action.command === 'new_tab').length
          const selectedTabs = actions.reduce((maximum, action) => {
            const tab = typeof action.tab === 'number' ? action.tab : Number(action.tab)
            return Number.isFinite(tab) ? Math.max(maximum, tab + 1) : maximum
          }, 1)
          const resultTabs = Number(result?.tab_count ?? result?.tabs_count)
          const tabCount = Number.isFinite(resultTabs) && resultTabs > 0
            ? resultTabs
            : Math.max(1 + openedTabs, selectedTabs)
          const sessionNode = connected.find(item => item.type === 'pickle.load')
          const sessionPlatform = typeof sessionNode?.settings.platform === 'string'
            ? sessionNode.settings.platform.trim()
            : ''
          const recoveryNode = connected.find(item => item.type === 'browser.error_handler')
          const retries = typeof recoveryNode?.settings.retries === 'number'
            ? recoveryNode.settings.retries
            : Number(recoveryNode?.settings.retries ?? 0)
          const browser = typeof node.settings.browser_channel === 'string' && node.settings.browser_channel
            ? node.settings.browser_channel
            : typeof node.settings.browser === 'string'
              ? node.settings.browser
              : 'Chrome'
          const providerLabel = node.type === 'browser.extension'
            ? 'Browser Agent · Chrome / Edge'
            : `Playwright · ${browser === 'chromium' ? 'Chromium' : browser}`
          const stateLabel = status === 'failed'
            ? 'Needs attention'
            : status === 'running'
              ? `Running · ${tabCount} tab${tabCount === 1 ? '' : 's'}`
              : `Ready · ${tabCount} tab${tabCount === 1 ? '' : 's'}`

          return {
            providerLabel,
            session: sessionNode ? sessionPlatform || 'Pickle loaded' : 'Fresh session',
            tabs: `${tabCount} page${tabCount === 1 ? '' : 's'}`,
            commands: `${actions.length} action${actions.length === 1 ? '' : 's'}`,
            recovery: recoveryNode
              ? retries > 0 ? `${retries} retr${retries === 1 ? 'y' : 'ies'}` : 'Enabled'
              : 'Dynamic',
            status: stateLabel,
          }
        })() : undefined

        return {
          id: node.id,
          type: 'studio',
          draggable:
            node.settings.__cliptora_ui_pinned !== true,
          position: node.position ?? {
            x: 80 + (index % 3) * 260,
            y: 60 + Math.floor(index / 3) * 150,
          },
          data: {
            label: customLabel,
            pinned:
              node.settings.__cliptora_ui_pinned === true,
            note:
              node.settings.__cliptora_ui_note_visible === true &&
              typeof node.settings.__cliptora_ui_notes === 'string'
                ? node.settings.__cliptora_ui_notes
                : undefined,
            nodeType: node.type,
            subtitle,
            meta,
            settings: node.settings,
            outputMode:
              result?.state === 'completed'
                ? outputMode
                : undefined,
            status,
            run,
            browserProvider,
          },
          selected: selectedId === node.id,
        }
      })
}

export function useWorkflowStudio({
  projectId,
  initialWorkflowId = null,
  initialName = 'Untitled Workflow',
  initialNodes = [],
  onSaved,
  onClose,
  backTarget,
}: WorkflowStudioProps) {
  const [catalog, setCatalog] = useState<WorkflowCatalogItem[]>([])
  const [typeCatalog, setTypeCatalog] = useState<WorkflowTypeCatalogResponse | null>(null)
  const [typeCatalogError, setTypeCatalogError] = useState<string | null>(null)

  const [templates, setTemplates] = useState<WorkflowTemplate[]>([])
  const [definitions, setDefinitions] = useState<WorkflowDefinition[]>([])
  const [sources, setSources] = useState<WorkflowSource[]>([])
  const [runs, setRuns] = useState<WorkflowRun[]>([])
  const [versions, setVersions] = useState<WorkflowVersion[]>([])
  const [activeId, setActiveId] = useState<number | null>(null)
  const activeIdRef = useRef<number | null>(null)
  const [name, setNameState] = useState(initialName)
  const nameRef = useRef(initialName)
  const [editHistory, setEditHistory] = useState<WorkflowEditHistory['entries']>([])
  const [historyCanUndo, setHistoryCanUndo] = useState(false)
  const [historyCanRedo, setHistoryCanRedo] = useState(false)
  const editQueue = useRef<Promise<void>>(Promise.resolve())
  const editPersisting = useRef(0)
  const pendingNameEdit = useRef<{ name: string; label: string } | null>(null)
  const nameEditTimer = useRef<number | null>(null)
  const [persistenceVersion, setPersistenceVersion] = useState(0)

  const [nodes, setNodesState] = useState<WorkflowNode[]>(() => clone(initialNodes))
  const nodesRef = useRef<WorkflowNode[]>(clone(initialNodes))
  const [historyVersion, setHistoryVersion] = useState(0)

  const nodeHistory = useRef<{
    past: WorkflowNode[][]
    future: WorkflowNode[][]
  }>({ past: [], future: [] })

  const [selectedId, setSelectedId] = useState<string | null>(null)
  const [jsonEditor, setJsonEditor] = useState('{}')
  const [jsonError, setJsonError] = useState<string | null>(null)
  const [sourceId, setSourceId] = useState<number | null>(null)
  const [run, setRun] = useState<WorkflowRun | null>(null)
  const activeWorkflowRun = useMemo(() => liveWorkflowRun(runs, activeId, run), [runs, activeId, run])
  const runRef = useRef<WorkflowRun | null>(null)
  const [stepDisplayBaseline, setStepDisplayBaseline] =
    useState<StepDisplayBaseline | null>(null)

  // Only store output counts, not the complete artifact JSON.
  const [artifactItemCounts, setArtifactItemCounts] =
    useState<Record<string, number | null>>({})

  const requestedArtifactCounts = useRef<Set<string>>(new Set())

  const [working, setWorking] = useState(false)
  const [canvasDragging, setCanvasDragging] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [message, setMessage] = useState('')
  const [page, setPage] = useState<Mode>('nodes')
  const [autoRefresh, setAutoRefresh] = useState(true)
  const pollingEnabled = page === 'nodes' || autoRefresh

  const [liveLoopView, setLiveLoopView] = useState(() => {
    try {
      return window.localStorage.getItem('cliptora.workflow.live-loop') !== 'false'
    } catch {
      return true
    }
  })

  useEffect(() => {
    try {
      window.localStorage.setItem(
        'cliptora.workflow.live-loop',
        String(liveLoopView),
      )
    } catch {
      // Private or disabled browser storage.
    }
  }, [liveLoopView])

  const [nodeSearch, setNodeSearch] = useState('')
  const [nodeGroup, setNodeGroup] = useState('All')

  const [inspectorTab, setInspectorTab] =
    useState<'settings' | 'wiring'>('settings')

  const [libraryOpen, setLibraryOpen] = useState(() => {
    try {
      const saved = window.localStorage.getItem('cliptora.workflow.libraryOpen')
      return saved === null ? initialWorkflowId === null : saved === 'true'
    } catch {
      return initialWorkflowId === null
    }
  })

  const toolSearchRef = useRef<HTMLInputElement>(null)
  const lastSavedSnapshot = useRef(workflowSnapshot(initialName, []))
  const failedAutoSaveSnapshot = useRef('')
  const saveInProgress = useRef(false)
  const startInProgress = useRef(false)

  const [pendingForm, setPendingForm] =
    useState<PendingFormExecution | null>(null)

  const pendingFormRef =
    useRef<PendingFormExecution | null>(null)

  const formSubmittingRef = useRef(false)

  const closeForm = () => {
    if (formSubmittingRef.current) return

    pendingFormRef.current = null
    setPendingForm(null)
  }

  const applyHistoryPayload = useCallback((payload: WorkflowEditHistory) => {
    setEditHistory(payload.entries)
    setHistoryCanUndo(payload.can_undo)
    setHistoryCanRedo(payload.can_redo)
  }, [])

  const replaceName = useCallback((next: string) => {
    nameRef.current = next
    setNameState(next)
  }, [])

  const applyHistoryDefinition = useCallback((definition: WorkflowDefinition) => {
    const replacement = clone(definition.nodes)
    replaceName(definition.name)
    nodesRef.current = replacement
    setNodesState(replacement)
    nodeHistory.current = { past: [], future: [] }
    lastSavedSnapshot.current = workflowSnapshot(definition.name, replacement)
    failedAutoSaveSnapshot.current = ''
    setDefinitions(previous => [
      definition,
      ...previous.filter(item => item.id !== definition.id),
    ])
    setHistoryVersion(version => version + 1)
  }, [replaceName])

  const recordEdit = useCallback((
    label: string,
    snapshotName: string,
    snapshotNodes: WorkflowNode[],
  ): Promise<void> => {
    const definitionId = activeIdRef.current
    if (definitionId === null) return Promise.resolve()

    const submittedNodes = clone(snapshotNodes)
    const submittedName = snapshotName.trim() || 'Untitled Workflow'
    editPersisting.current += 1
    setHistoryCanRedo(false)

    editQueue.current = editQueue.current
      .catch(() => undefined)
      .then(async () => {
        const payload = await api<WorkflowEditHistory>(
          `/workflows/${projectId}/definitions/${definitionId}/edits`,
          {
            method: 'POST',
            body: JSON.stringify({
              name: submittedName,
              nodes: submittedNodes,
              action_label: label,
            }),
          },
        )
        if (activeIdRef.current === definitionId) {
          applyHistoryPayload(payload)
        }
        if (payload.definition && activeIdRef.current === definitionId) {
          lastSavedSnapshot.current = workflowSnapshot(
            payload.definition.name,
            payload.definition.nodes,
          )
          setDefinitions(previous => [
            payload.definition!,
            ...previous.filter(item => item.id !== definitionId),
          ])
        }
        nodeHistory.current = { past: [], future: [] }
        setHistoryVersion(version => version + 1)
      })
      .catch(reason => setError(errorMessage(reason)))
      .finally(() => {
        editPersisting.current = Math.max(0, editPersisting.current - 1)
        setPersistenceVersion(version => version + 1)
      })

    return editQueue.current
  }, [applyHistoryPayload, projectId])

  const flushPendingNameEdit = useCallback(() => {
    if (nameEditTimer.current !== null) {
      window.clearTimeout(nameEditTimer.current)
      nameEditTimer.current = null
    }
    const pending = pendingNameEdit.current
    pendingNameEdit.current = null
    return pending
      ? recordEdit(pending.label, pending.name, nodesRef.current)
      : editQueue.current
  }, [recordEdit])

  const setName: Dispatch<SetStateAction<string>> = useCallback(value => {
    const previous = nameRef.current
    const next = typeof value === 'function' ? value(previous) : value
    if (next === previous) return

    replaceName(next)
    pendingNameEdit.current = {
      name: next,
      label: `Typed workflow name “${next.trim() || 'Untitled Workflow'}”`,
    }
    if (nameEditTimer.current !== null) window.clearTimeout(nameEditTimer.current)
    nameEditTimer.current = window.setTimeout(() => {
      void flushPendingNameEdit()
    }, 450)
  }, [flushPendingNameEdit, replaceName])

  const setNodes: Dispatch<SetStateAction<WorkflowNode[]>> =
    useCallback(value => {
      const previous = nodesRef.current
      const next =
        typeof value === 'function'
          ? value(previous)
          : value

      if (sameNodes(previous, next)) return

      nodeHistory.current.past.push(clone(previous))
      if (nodeHistory.current.past.length > 100) nodeHistory.current.past.shift()
      nodeHistory.current.future = []
      nodesRef.current = next
      setNodesState(next)
      void recordEdit(describeNodeChange(previous, next), nameRef.current, next)
      setHistoryVersion(version => version + 1)
    }, [recordEdit])

  const setNodesTransient: Dispatch<SetStateAction<WorkflowNode[]>> =
    useCallback(value => {
      const next =
        typeof value === 'function'
          ? value(nodesRef.current)
          : value

      nodesRef.current = next
      setNodesState(next)
    }, [])

  const replaceNodes = useCallback((next: WorkflowNode[]) => {
    const replacement = clone(next)

    nodeHistory.current = {
      past: [],
      future: [],
    }

    nodesRef.current = replacement
    setNodesState(replacement)
    setHistoryVersion(version => version + 1)
  }, [])

  const commitNodeHistory = useCallback((before: WorkflowNode[]) => {
    if (sameNodes(before, nodesRef.current)) return

    nodeHistory.current.past.push(clone(before))

    if (nodeHistory.current.past.length > 100) {
      nodeHistory.current.past.shift()
    }

    nodeHistory.current.future = []
    void recordEdit(
      describeNodeChange(before, nodesRef.current),
      nameRef.current,
      nodesRef.current,
    )
    setHistoryVersion(version => version + 1)
  }, [recordEdit])

  const moveHistory = useCallback(async (direction: 'undo' | 'redo') => {
    const definitionId = activeIdRef.current
    if (definitionId === null) return
    await flushPendingNameEdit()
    await editQueue.current
    try {
      const payload = await api<WorkflowEditHistory>(
        `/workflows/${projectId}/definitions/${definitionId}/edits/${direction}`,
        { method: 'POST' },
      )
      applyHistoryPayload(payload)
      if (payload.definition) applyHistoryDefinition(payload.definition)
      setMessage(direction === 'undo' ? 'Change undone.' : 'Change redone.')
    } catch (reason) {
      setError(errorMessage(reason))
    }
  }, [applyHistoryDefinition, applyHistoryPayload, flushPendingNameEdit, projectId])

  const undo = useCallback(() => void moveHistory('undo'), [moveHistory])
  const redo = useCallback(() => void moveHistory('redo'), [moveHistory])

  const moveToEdit = useCallback(async (version: number) => {
    const definitionId = activeIdRef.current
    if (definitionId === null) return
    await flushPendingNameEdit()
    await editQueue.current
    try {
      const payload = await api<WorkflowEditHistory>(
        `/workflows/${projectId}/definitions/${definitionId}/edits/${version}`,
        { method: 'POST' },
      )
      applyHistoryPayload(payload)
      if (payload.definition) applyHistoryDefinition(payload.definition)
      setMessage(`Moved to edit ${version}.`)
    } catch (reason) {
      setError(errorMessage(reason))
    }
  }, [applyHistoryDefinition, applyHistoryPayload, flushPendingNameEdit, projectId])

  const canUndo = useMemo(
    () => historyCanUndo || nodeHistory.current.past.length > 0,
    [historyCanUndo, historyVersion],
  )

  const canRedo = useMemo(
    () => historyCanRedo,
    [historyCanRedo],
  )

  useEffect(() => {
    try {
      window.localStorage.setItem(
        'cliptora.workflow.libraryOpen',
        String(libraryOpen),
      )
    } catch {
      // Storage unavailable.
    }
  }, [libraryOpen])

  const showToolLibrary = () => {
    setLibraryOpen(true)
    window.requestAnimationFrame(
      () => toolSearchRef.current?.focus(),
    )
  }

  const editorMedia = useEditor(state => state.media)
  const fileInput = useRef<HTMLInputElement>(null)
  const importInput = useRef<HTMLInputElement>(null)
  const flow = useRef<ReactFlowInstance<StudioFlowNode, Edge> | null>(null)
  const selected = nodes.find(node => node.id === selectedId) ?? null

  const refreshTypeCatalog = useCallback(async () => {
    try {
      const next = await fetchWorkflowTypeCatalog()
      setTypeCatalog(next)
      setTypeCatalogError(null)
    } catch (reason) {
      setTypeCatalogError(errorMessage(reason))
    }
  }, [])

  useEffect(() => {
    let active = true

    void fetchWorkflowTypeCatalog()
      .then(next => {
        if (active) {
          setTypeCatalog(next)
          setTypeCatalogError(null)
        }
      })
      .catch(reason => {
        if (active) {
          setTypeCatalogError(errorMessage(reason))
        }
      })

    return () => {
      active = false
    }
  }, [projectId])

  const localTypeDecision = useCallback((
    sourceType: string,
    targetType: string,
    targetSettings: Record<string, unknown> = {},
    sourceSettings: Record<string, unknown> = {},
  ): TypeLinkDecision => {
    const sourceEntry = typeCatalog?.nodes.find(
      item => item.node_type === sourceType,
    )

    const targetEntry = typeCatalog?.nodes.find(
      item => item.node_type === targetType,
    )

    const source =
      asContract(sourceSettings.type_output_schema) ??
      asContract(sourceEntry?.output_contract)

    const target =
      asContract(targetSettings.type_input_schema) ??
      asContract(targetEntry?.input_contract)

    const report = previewTypedLink(source, target)
    const mode = String(targetSettings.type_validation_mode ?? 'legacy')
    const strict = mode === 'strict' || mode === 'auto'
    const blocked = strict && report.status === 'requires_mapping'

    const message =
      report.status === 'requires_mapping'
        ? `Type mismatch: ${report.issues.slice(0, 3).join('; ')}. ${
            blocked
              ? 'Choose Adapt and approve a mapping before connecting.'
              : 'Connection kept in legacy mode; configure a mapping before typed execution.'
          }`
        : report.status === 'unknown'
          ? 'Type contract not fully declared; the backend will validate at execution.'
          : 'Type contracts are compatible.'

    return {
      allowed: !blocked,
      status: report.status,
      issues: report.issues,
      message,
    }
  }, [typeCatalog])

  const checkTypeConnection = useCallback(async (
    sourceType: string,
    targetType: string,
    targetSettings: Record<string, unknown> = {},
    sourceSettings: Record<string, unknown> = {},
  ): Promise<TypeLinkDecision> => {
    const local = localTypeDecision(
      sourceType,
      targetType,
      targetSettings,
      sourceSettings,
    )

    if (!local.allowed) return local

    const sourceEntry = typeCatalog?.nodes.find(
      item => item.node_type === sourceType,
    )

    const targetEntry = typeCatalog?.nodes.find(
      item => item.node_type === targetType,
    )

    if (
      !sourceEntry ||
      !targetEntry ||
      sourceEntry.contract_status !== 'declared' ||
      targetEntry.contract_status !== 'declared' ||
      !Object.keys(sourceEntry.output_contract).length ||
      !Object.keys(targetEntry.input_contract).length
    ) {
      return local
    }

    try {
      const server = await checkWorkflowTypeConnection({
        source_type: sourceType,
        target_type: targetType,
      })

      const overridden = Boolean(
        asContract(sourceSettings.type_output_schema) ||
        asContract(targetSettings.type_input_schema),
      )

      const status = overridden ? local.status : server.status
      const issues = overridden ? local.issues : server.issues
      const mode = String(targetSettings.type_validation_mode ?? 'legacy')

      const blocked =
        (mode === 'strict' || mode === 'auto') &&
        status === 'requires_mapping'

      return {
        allowed: !blocked,
        status,
        issues,
        message:
          status === 'requires_mapping'
            ? `Type mismatch: ${issues.slice(0, 3).join('; ')}. ${
                blocked
                  ? 'Approve an adapter rule first.'
                  : 'Legacy connection allowed with a mapping warning.'
              }`
            : status === 'unknown' || status === 'runtime_check'
              ? 'Connection added; actual input will be checked at runtime.'
              : 'Type contracts compatible.',
      }
    } catch (reason) {
      const mode = String(targetSettings.type_validation_mode ?? 'legacy')

      if (mode === 'strict' || mode === 'auto') {
        return {
          allowed: false,
          status: 'unknown',
          issues: [errorMessage(reason)],
          message: 'Cannot verify a Strict/Auto typed connection while the Type Registry API is unavailable.',
        }
      }

      return {
        ...local,
        message: `Live type check unavailable (${errorMessage(reason)}); legacy link can be saved.`,
      }
    }
  }, [localTypeDecision, typeCatalog])

  const selectedCatalog = catalog.find(
    item => item.type === selected?.type,
  )

  const hasVideoSource = nodes.some(
    node => VIDEO_SOURCE_TYPES.has(node.type),
  )

  const restoreRun = useCallback((
    workflowId: number,
    items: WorkflowRun[],
  ) => {
    const matching = items.filter(
      item => workflowIdOfRun(item) === workflowId,
    )

    const persistedId = savedRunId(projectId, workflowId)
    const persisted = matching.find(item => item.id === persistedId)
    const active = matching.find(item =>
      ['queued', 'running', 'waiting_input', 'cancelling'].includes(item.state),
    )
    const richest = [...matching].sort((left, right) => {
      const completed = (item: WorkflowRun) => Object.values(
        item.results,
      ).filter(result => result.state === 'completed').length

      return completed(right) - completed(left) || right.id - left.id
    })[0]
    const persistedHasExecutionData = Boolean(
      persisted && Object.keys(persisted.results).length,
    )
    const preferred =
      active ??
      (persistedHasExecutionData ? persisted : null) ??
      richest ??
      matching[0] ??
      null

    setRun(preferred)

    if (
      persistedId !== null &&
      !matching.some(item => item.id === persistedId)
    ) {
      void api<WorkflowRun>(
        `/workflows/${projectId}/runs/${persistedId}`,
      )
        .then(saved => {
          if (
            activeIdRef.current !== workflowId ||
            workflowIdOfRun(saved) !== workflowId
          ) {
            return
          }

          setRun(current =>
            current &&
            workflowIdOfRun(current) === workflowId &&
            current.id !== matching[0]?.id
              ? current
              : saved,
          )

          setRuns(previous =>
            previous.some(item => item.id === saved.id)
              ? previous
              : [...previous, saved].sort(
                  (left, right) => right.id - left.id,
                ),
          )
        })
        .catch(() => {
          // Keep the latest available run.
        })
    }
  }, [projectId])

  const reload = useCallback(async () => {
    const [
      catalogRows,
      templateRows,
      definitionRows,
      sourceRows,
      runRows,
    ] = await Promise.all([
      api<WorkflowCatalogItem[]>('/workflows/catalog'),
      api<WorkflowTemplate[]>('/workflows/templates'),
      api<WorkflowDefinition[]>(`/workflows/${projectId}/definitions`),
      api<WorkflowSource[]>(`/workflows/${projectId}/sources`),
      api<WorkflowRun[]>(`/workflows/${projectId}/runs`),
    ])

    setCatalog(catalogRows)
    setTemplates(templateRows)
    setDefinitions(definitionRows)
    setSources(sourceRows)
    setRuns(runRows)

    const requested = initialWorkflowId
      ? definitionRows.find(item => item.id === initialWorkflowId)
      : null

    if (requested) {
      activeIdRef.current = requested.id
      lastSavedSnapshot.current = workflowSnapshot(
        requested.name,
        requested.nodes,
      )

      setActiveId(requested.id)
      setEditHistory([])
      setHistoryCanUndo(false)
      setHistoryCanRedo(false)
      replaceName(requested.name)
      replaceNodes(requested.nodes)
      setSelectedId(preferredNode(requested.nodes))
      setSourceId(sourceIdFromNodes(requested.nodes))
      restoreRun(requested.id, runRows)

      void api<WorkflowVersion[]>(
        `/workflows/${projectId}/definitions/${requested.id}/versions`,
      )
        .then(setVersions)
        .catch(err => setError(errorMessage(err)))
      void api<WorkflowEditHistory>(
        `/workflows/${projectId}/definitions/${requested.id}/edits`,
      )
        .then(applyHistoryPayload)
        .catch(err => setError(errorMessage(err)))
    } else if (initialWorkflowId) {
      setRun(null)
      setError(
        'Workflow not found or it does not belong to this project.',
      )
    }
  }, [
    projectId,
    initialWorkflowId,
    replaceNodes,
    replaceName,
    restoreRun,
    applyHistoryPayload,
  ])

  useEffect(() => {
    let disposed = false

    void reload().catch(err => {
      if (!disposed) {
        setError(errorMessage(err))
      }
    })

    return () => {
      disposed = true
    }
  }, [reload])

  const applyRunsSnapshot = useCallback((rows: WorkflowRun[]) => {
    const workflowId = activeIdRef.current
    const persistedId =
      workflowId !== null
        ? savedRunId(projectId, workflowId)
        : null

    setRuns(previous => {
      const archived = previous.find(
        item => item.id === persistedId,
      )

      return archived && !rows.some(item => item.id === archived.id)
        ? [...rows, archived].sort(
            (left, right) => right.id - left.id,
          )
        : rows
    })

    const liveRun = workflowId === null
      ? null
      : rows.find(item =>
          workflowIdOfRun(item) === workflowId &&
          ['queued', 'running', 'waiting_input', 'cancelling'].includes(item.state),
        ) ?? null

    const current = runRef.current
    const shouldFollowLiveRun = Boolean(
      liveRun &&
      liveRun.id !== current?.id &&
      (
        !current ||
        workflowIdOfRun(current) !== workflowId ||
        !['queued', 'running', 'waiting_input', 'cancelling'].includes(current.state) ||
        liveRun.id > current.id
      ),
    )

    if (liveRun && shouldFollowLiveRun) {
      runRef.current = liveRun
      setStepDisplayBaseline(null)
      setRun(liveRun)
      setMessage(`Live workflow run #${liveRun.id} detected.`)
      setError(null)
      return
    }

    const refreshed = rows.find(item => item.id === current?.id)
    if (refreshed) {
      runRef.current = refreshed
      setRun(refreshed)
    }
  }, [projectId])

  const applyRealtimeRunUpdate = useCallback((next: WorkflowRun, isNew: boolean) => {
    setRuns(previous =>
      [
        next,
        ...previous.filter(item => item.id !== next.id),
      ]
        .sort((left, right) => right.id - left.id)
        .slice(0, 40),
    )

    const workflowId = activeIdRef.current
    const current = runRef.current
    const isActiveState = ['queued', 'running', 'waiting_input', 'cancelling'].includes(next.state)
    const matchesWorkflow = workflowId !== null && workflowIdOfRun(next) === workflowId

    const shouldFollow = Boolean(
      matchesWorkflow &&
      isActiveState &&
      next.id !== current?.id &&
      (
        !current ||
        workflowIdOfRun(current) !== workflowId ||
        !['queued', 'running', 'waiting_input', 'cancelling'].includes(current.state) ||
        next.id > current.id
      ),
    )

    if (shouldFollow) {
      runRef.current = next
      setStepDisplayBaseline(null)
      setRun(next)
      setMessage(`Live workflow run #${next.id} ${isNew ? 'started' : 'detected'}.`)
      setError(null)
      return
    }

    if (current && current.id === next.id) {
      const wasActive = ['queued', 'running', 'waiting_input', 'cancelling'].includes(current.state)
      runRef.current = next
      setRun(next)

      if (wasActive && ['completed', 'failed', 'cancelled'].includes(next.state)) {
        if (next.state === 'failed') {
          setMessage('')
          setError(
            next.error?.trim()
              ? `Run failed: ${next.error}`
              : 'Run failed without a technical error message.',
          )
        } else {
          setMessage(
            next.state === 'completed'
              ? 'Workflow finished. Inspect node artifacts before applying edits.'
              : 'Run cancelled',
          )
        }
      }
    }
  }, [])

  const realtimeState = useWorkflowRealtime({
    projectId,
    enabled: pollingEnabled,
    onSnapshot: applyRunsSnapshot,
    onRunUpdate: applyRealtimeRunUpdate,
  })

  const refreshRuns = useCallback(async (signal?: AbortSignal) => {
    const rows = await api<WorkflowRun[]>(
      `/workflows/${projectId}/runs`,
      { signal },
    )
    if (signal?.aborted) return
    applyRunsSnapshot(rows)
  }, [projectId, applyRunsSnapshot])

  useEffect(() => {
    runRef.current = run
  }, [run])

  useEffect(() => {
    // Fallback HTTP polling only when WebSocket is not connected.
    if (!pollingEnabled || realtimeState === 'connected') return
    const controller = new AbortController()
    let pending = false
    const timer = window.setInterval(async () => {
      if (pending || document.hidden) return
      pending = true
      try {
        await refreshRuns(controller.signal)
      } catch {
        // Keep the current canvas state during a transient sync failure.
      } finally {
        pending = false
      }
    }, 2000)

    return () => {
      controller.abort()
      window.clearInterval(timer)
    }
  }, [refreshRuns, pollingEnabled, realtimeState])

  const getRunDetails = useCallback(
    (id: number) =>
      api<WorkflowRun>(
        `/workflows/${projectId}/runs/${id}`,
      ),
    [projectId],
  )

  useEffect(() => {
    if (
      !run ||
      activeId === null ||
      workflowIdOfRun(run) !== activeId
    ) {
      return
    }

    try {
      window.localStorage.setItem(
        selectedRunKey(projectId, activeId),
        String(run.id),
      )
    } catch {
      // Storage unavailable.
    }
  }, [run?.id, activeId, projectId])

  useEffect(() => {
    if (!selected) {
      setJsonEditor('{}')
      setJsonError(null)
      return
    }

    setJsonEditor(JSON.stringify(selected.settings, null, 2))
    setJsonError(null)
  }, [selectedId, selected?.settings])

  useEffect(() => {
    setSourceId(sourceIdFromNodes(nodes))

    if (
      selectedId &&
      !nodes.some(node => node.id === selectedId)
    ) {
      setSelectedId(preferredNode(nodes))
    }
  }, [nodes, selectedId])

  useEffect(() => {
    if (
      !pollingEnabled || realtimeState === 'connected' || !run ||
      !['queued', 'running', 'waiting_input', 'cancelling'].includes(run.state)
    ) {
      return
    }

    let live = true

    const timer = window.setInterval(() => {
      void api<WorkflowRun>(
        `/workflows/${projectId}/runs/${run.id}`,
      )
        .then(next => {
          if (!live) return

          setRun(next)

          setRuns(previous =>
            [
              next,
              ...previous.filter(item => item.id !== next.id),
            ].sort((left, right) => right.id - left.id),
          )

          if (
            next.state === 'completed' ||
            next.state === 'failed' ||
            next.state === 'cancelled'
          ) {
            if (next.state === 'failed') {
              setMessage('')
              setError(
                next.error?.trim()
                  ? `Run failed: ${next.error}`
                  : 'Run failed without a technical error message.',
              )
            } else {
              setMessage(
                next.state === 'completed'
                  ? 'Workflow finished. Inspect node artifacts before applying edits.'
                  : 'Run cancelled',
              )
            }
          }
        })
        .catch(err => {
          if (live) {
            setError(errorMessage(err))
          }
        })
    }, 1400)

    return () => {
      live = false
      window.clearInterval(timer)
    }
  }, [run?.id, run?.state, projectId, pollingEnabled, realtimeState])

  const groups = useMemo(
    () => [...new Set(catalog.map(item => item.group))],
    [catalog],
  )

  const visibleCatalog = useMemo(
    () =>
      catalog.filter(
        item =>
          (nodeGroup === 'All' || item.group === nodeGroup) &&
          `${item.label} ${item.type}`
            .toLowerCase()
            .includes(nodeSearch.toLowerCase()),
      ),
    [catalog, nodeGroup, nodeSearch],
  )

  const updateNode = (id: string, delta: Partial<WorkflowNode>) =>
    setNodes(previous =>
      previous.map(node =>
        node.id === id
          ? { ...node, ...delta }
          : node,
      ),
    )

  const setWorkflowSourceId = (value: number | null) => {
    const nextId =
      typeof value === 'number' &&
      Number.isInteger(value) &&
      value > 0
        ? value
        : null

    setSourceId(nextId)

    setNodes(previous =>
      previous.map(node => {
        if (
          !VIDEO_SOURCE_TYPES.has(node.type) ||
          node.settings.source_id === nextId
        ) {
          return node
        }

        return {
          ...node,
          settings: {
            ...node.settings,
            source_id: nextId,
          },
        }
      }),
    )
  }

  const updateSelectedSettings = (
    patch: Record<string, unknown>,
  ) => {
    if (!selected) return

    const settings = {
      ...selected.settings,
      ...patch,
    }

    updateNode(selected.id, { settings })
    setJsonEditor(JSON.stringify(settings, null, 2))
  }

  const updateSelectedSetting = (key: string, value: unknown) => {
    updateSelectedSettings({ [key]: value })
  }

  const addNode = (
    type: string,
    position?: { x: number; y: number },
  ) => {
    const item = catalog.find(candidate => candidate.type === type)

    if (
      !item ||
      item.status !== 'implemented' ||
      nodes.length >= 100
    ) {
      return
    }

    if (type === 'core.video_source' || type === 'core.project_context') {
      const existing = nodes.find(node => node.type === type)

      if (existing) {
        setSelectedId(existing.id)
        setJsonEditor(JSON.stringify(existing.settings, null, 2))
        return
      }
    }

    const id = uid(type, nodes.map(node => node.id))

    const next: WorkflowNode = {
      id,
      type,
      when: 'always',
      retry_limit: defaultRetryLimit(type),
      cache: type !== 'core.project_context',
      settings: structuredClone(item.settings),
      depends_on: [],
      position: position ?? {
        x: 80 + (nodes.length % 3) * 260,
        y: 60 + Math.floor(nodes.length / 3) * 150,
      },
    }

    setNodes(previous => [...previous, next])
    setSelectedId(id)
    setJsonEditor(JSON.stringify(next.settings, null, 2))
    setMessage('New node added. Check its dependencies before running.')
  }

  const removeNode = (id: string) => {
    if (
      nodes.find(node => node.id === id)?.type === 'core.video_source'
    ) {
      setSourceId(null)
    }

    setNodes(previous =>
      previous
        .filter(node => node.id !== id)
        .map(node => {
          const sourceHandles =
            node.settings.__cliptora_ui_source_handles

          const nextHandles =
            sourceHandles &&
            typeof sourceHandles === 'object' &&
            !Array.isArray(sourceHandles)
              ? Object.fromEntries(
                  Object.entries(sourceHandles).filter(
                    ([sourceId]) => sourceId !== id,
                  ),
                )
              : sourceHandles

          const typedHandles =
            node.settings.__cliptora_ui_target_handles

          const nextTypedHandles =
            typedHandles &&
            typeof typedHandles === 'object' &&
            !Array.isArray(typedHandles)
              ? Object.fromEntries(
                  Object.entries(typedHandles).filter(
                    ([sourceId]) => sourceId !== id,
                  ),
                )
              : typedHandles

          return {
            ...node,
            depends_on: node.depends_on.filter(
              dep => dep !== id,
            ),
            settings: {
              ...node.settings,
              __cliptora_ui_source_handles: nextHandles,
              __cliptora_ui_target_handles: nextTypedHandles,
            },
          }
        }),
    )

    setSelectedId(previous =>
      previous === id ? null : previous,
    )
  }

  /*
   * Read actual node artifacts when the Run summary does not include
   * an explicit output count.
   *
   * No fake count is shown when the artifact cannot be read.
   */
  const effectiveStepDisplayBaseline = useMemo(() => {
    if (!run) return null

    if (stepDisplayBaseline?.stepRunId === run.id) {
      return stepDisplayBaseline
    }

    if (
      run.execution_mode !== 'step' ||
      !run.target_node_id
    ) {
      return null
    }

    const upstream = upstreamNodeIds(nodes, run.target_node_id)
    const upstreamSet = new Set(upstream)

    const baseline = runs
      .filter(item =>
        item.id !== run.id &&
        workflowIdOfRun(item) === workflowIdOfRun(run) &&
        item.source_id === run.source_id,
      )
      .sort((left, right) => {
        const completed = (item: WorkflowRun) => Object.entries(
          item.results,
        ).filter(([nodeId, result]) =>
          upstreamSet.has(nodeId) && result.state === 'completed',
        ).length

        return completed(right) - completed(left) || right.id - left.id
      })[0]

    if (!baseline) return null

    return {
      stepRunId: run.id,
      targetNodeId: run.target_node_id,
      upstreamNodeIds: upstream,
      run: baseline,
    }
  }, [run, runs, nodes, stepDisplayBaseline])

  const displayedResults = useMemo(() => {
    const current = run?.results ?? {}

    if (
      !run ||
      !effectiveStepDisplayBaseline ||
      effectiveStepDisplayBaseline.stepRunId !== run.id
    ) {
      return current
    }

    const merged = { ...current }

    for (const nodeId of effectiveStepDisplayBaseline.upstreamNodeIds) {
      if (merged[nodeId]) continue

      const historical = effectiveStepDisplayBaseline.run.results[nodeId]

      if (historical?.state === 'completed') {
        merged[nodeId] = historical
      }
    }

    return merged
  }, [run, effectiveStepDisplayBaseline])

  const displayedResultRunId = useCallback((nodeId: string) => {
    if (
      run &&
      effectiveStepDisplayBaseline?.stepRunId === run.id &&
      !run.results[nodeId] &&
      effectiveStepDisplayBaseline.upstreamNodeIds.includes(nodeId)
    ) {
      return effectiveStepDisplayBaseline.run.id
    }

    return run?.id ?? 0
  }, [run, effectiveStepDisplayBaseline])

  useEffect(() => {
    if (!run?.id) return

    const candidates = nodes
      .filter(node => {
        const result = displayedResults[node.id]
        const key = `${displayedResultRunId(node.id)}:${node.id}`

        return (
          result?.state === 'completed' &&
          explicitOutputCount(result) === null &&
          !Object.prototype.hasOwnProperty.call(
            artifactItemCounts,
            key,
          ) &&
          !requestedArtifactCounts.current.has(key)
        )
      })
      .slice(0, 3)

    for (const node of candidates) {
      const artifactRunId = displayedResultRunId(node.id)
      const key = `${artifactRunId}:${node.id}`

      requestedArtifactCounts.current.add(key)

      void api<unknown>(
        `/workflows/${projectId}/runs/${artifactRunId}/artifacts/${encodeURIComponent(node.id)}`,
      )
        .then(artifact => {
          const count = countInlineOutput(artifact)

          setArtifactItemCounts(previous => ({
            ...previous,
            [key]: count,
          }))
        })
        .catch(() => {
          setArtifactItemCounts(previous => ({
            ...previous,
            [key]: null,
          }))
        })
    }
  }, [
    projectId,
    run?.id,
    displayedResults,
    displayedResultRunId,
    nodes,
    artifactItemCounts,
  ])

  const flowNodes = useMemo<StudioFlowNode[]>(
    () =>
      buildWorkflowPresentation({ nodes, catalog, sources, run, selectedId, displayedResults, displayedResultRunId, artifactItemCounts,
        failedStepNodeId: effectiveStepDisplayBaseline?.stepRunId === run?.id ? effectiveStepDisplayBaseline?.targetNodeId : undefined,
      }),
    [
      nodes,
      catalog,
      selectedId,
      run,
      displayedResults,
      displayedResultRunId,
      effectiveStepDisplayBaseline,
      sources,
      artifactItemCounts,
    ],
  )

  const flowEdges = useMemo<Edge[]>(
    () =>
      nodes.flatMap(node =>
        node.depends_on.map(dep => ({
          id: `${dep}:${node.id}`,
          source: dep,
          target: node.id,
          type: 'smoothstep',
          animated:
            run?.state === 'running' &&
            run.current_node === node.id,
        })),
      ),
    [
      nodes,
      run?.state,
      run?.current_node,
    ],
  )

  const connect = (connection: Connection) => {
    if (
      !connection.source ||
      !connection.target ||
      connection.source === connection.target
    ) {
      return
    }

    updateNode(connection.target, {
      depends_on: [
        ...new Set([
          ...(nodes.find(
            node => node.id === connection.target,
          )?.depends_on ?? []),
          connection.source,
        ]),
      ],
    })
  }

  const applySettings = () => {
    if (!selected) return

    try {
      const parsed: unknown = JSON.parse(jsonEditor)

      if (
        !parsed ||
        typeof parsed !== 'object' ||
        Array.isArray(parsed)
      ) {
        throw Error('Settings must be a JSON object')
      }

      updateNode(selected.id, {
        settings: parsed as Record<string, unknown>,
      })

      setJsonError(null)
      setMessage('Node settings updated. Save workflow to persist.')
    } catch (err) {
      setJsonError(errorMessage(err))
    }
  }

  const openDefinition = (definition: WorkflowDefinition) => {
    activeIdRef.current = definition.id
    lastSavedSnapshot.current = workflowSnapshot(
      definition.name,
      definition.nodes,
    )

    failedAutoSaveSnapshot.current = ''
    setActiveId(definition.id)
    setEditHistory([])
    setHistoryCanUndo(false)
    setHistoryCanRedo(false)
    replaceName(definition.name)
    replaceNodes(definition.nodes)
    setSelectedId(preferredNode(definition.nodes))
    setSourceId(sourceIdFromNodes(definition.nodes))
    restoreRun(definition.id, runs)
    setJsonEditor(
      JSON.stringify(definition.nodes[0]?.settings ?? {}, null, 2),
    )
    setPage('nodes')
    setError(null)

    void api<WorkflowVersion[]>(
      `/workflows/${projectId}/definitions/${definition.id}/versions`,
    )
      .then(setVersions)
      .catch(err => setError(errorMessage(err)))
    void api<WorkflowEditHistory>(
      `/workflows/${projectId}/definitions/${definition.id}/edits`,
    )
      .then(applyHistoryPayload)
      .catch(err => setError(errorMessage(err)))
  }

  const openTemplate = (template: WorkflowTemplate) => {
    activeIdRef.current = null
    lastSavedSnapshot.current = ''
    failedAutoSaveSnapshot.current = ''
    setActiveId(null)
    setRun(null)
    setVersions([])
    setEditHistory([])
    setHistoryCanUndo(false)
    setHistoryCanRedo(false)
    replaceName(template.name)
    replaceNodes(template.nodes)
    setSelectedId(preferredNode(template.nodes))
    setSourceId(sourceIdFromNodes(template.nodes))
    setJsonEditor(
      JSON.stringify(template.nodes[0]?.settings ?? {}, null, 2),
    )
    setPage('nodes')
    setMessage(
      `Template loaded: ${template.name}. Save it to your project.`,
    )
  }

  const save = async (
    automatic = false,
  ): Promise<WorkflowDefinition | null> => {
    if (
      canvasDragging ||
      saveInProgress.current
    ) {
      return null
    }

    if (activeIdRef.current !== null) {
      await flushPendingNameEdit()
      await editQueue.current
    }

    const submittedName = name.trim()
    const submittedNodes = clone(nodesRef.current)
    const submittedSnapshot = workflowSnapshot(
      submittedName,
      submittedNodes,
    )

    const savedId = activeIdRef.current

    saveInProgress.current = true
    setWorking(true)
    setError(null)

    try {
      const data = {
        name: submittedName,
        nodes: submittedNodes,
        action_label: automatic ? 'Autosaved workflow' : 'Saved workflow',
      }

      const result = savedId
        ? await api<WorkflowDefinition>(
            `/workflows/${projectId}/definitions/${savedId}`,
            {
              method: 'PUT',
              body: JSON.stringify(data),
            },
          )
        : await api<WorkflowDefinition>(
            `/workflows/${projectId}/definitions`,
            {
              method: 'POST',
              body: JSON.stringify(data),
            },
          )

      activeIdRef.current = result.id
      setActiveId(result.id)
      lastSavedSnapshot.current = submittedSnapshot
      failedAutoSaveSnapshot.current = ''

      setDefinitions(previous => [
        result,
        ...previous.filter(item => item.id !== result.id),
      ])

      const history = await api<WorkflowEditHistory>(
        `/workflows/${projectId}/definitions/${result.id}/edits`,
      )
      applyHistoryPayload(history)

      await onSaved?.(result)

      setMessage(
        automatic
          ? 'Changes saved automatically.'
          : 'Workflow saved to MySQL.',
      )

      return result
    } catch (err) {
      if (automatic) {
        failedAutoSaveSnapshot.current = submittedSnapshot
      }

      setError(errorMessage(err))
      return null
    } finally {
      saveInProgress.current = false
      setWorking(false)
    }
  }

  const currentSnapshot = useMemo(
    () => workflowSnapshot(name, nodes),
    [name, nodes],
  )

  useEffect(() => {
    if (
      !nodes.length ||
      !name.trim() ||
      working ||
      canvasDragging ||
      editPersisting.current > 0 ||
      currentSnapshot === lastSavedSnapshot.current ||
      currentSnapshot === failedAutoSaveSnapshot.current
    ) {
      return
    }

    const timer = window.setTimeout(() => {
      void save(true)
    }, 650)

    return () => window.clearTimeout(timer)
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [
    currentSnapshot,
    working,
    canvasDragging,
    persistenceVersion,
  ])

  useEffect(() => {
    if (currentSnapshot === lastSavedSnapshot.current) return

    const warnBeforeLeaving = (event: BeforeUnloadEvent) => {
      event.preventDefault()
      event.returnValue = ''
    }

    window.addEventListener('beforeunload', warnBeforeLeaving)

    return () => {
      window.removeEventListener('beforeunload', warnBeforeLeaving)
    }
  }, [currentSnapshot])

  const requestForm = (
    targetNodeId?: string,
  ): boolean => {
    if (pendingFormRef.current) {
      return true
    }

    const currentNodes = nodesRef.current

    const byId = new Map(
      currentNodes.map(node => [node.id, node]),
    )

    const required = new Set<string>()

    if (targetNodeId) {
      const visit = (id: string) => {
        if (required.has(id)) return

        required.add(id)

        for (const dependency of
          byId.get(id)?.depends_on ?? []) {
          visit(dependency)
        }
      }

      visit(targetNodeId)
    }

    const forms = currentNodes.filter(node =>
      node.type === 'core.form_trigger' &&
      (
        !targetNodeId ||
        required.has(node.id)
      ),
    )

    if (!forms.length) {
      return false
    }

    if (forms.length !== 1) {
      setError(
        'Only one Form Trigger is supported per execution.',
      )
      return true
    }

    const form = forms[0]

    if (form.settings.enabled === false) {
      setError('Form Trigger is disabled.')
      return true
    }

    if (form.depends_on.length) {
      setError(
        'Form Trigger must be a root node.',
      )
      return true
    }

    if (form.settings.test_mode === true) {
      return false
    }

    const pending: PendingFormExecution = {
      nodeId: form.id,
      targetNodeId,
      settings: structuredClone(form.settings),
    }

    setError(null)
    pendingFormRef.current = pending
    setPendingForm(pending)

    return true
  }

  const startExecution = async (
    formValues?: FormValues,
  ) => {
    if (startInProgress.current) {
      if (formValues !== undefined) {
        throw new Error('An execution is already starting.')
      }

      return
    }

    startInProgress.current = true

    try {
      const definition = await save()
      if (!definition) {
        if (formValues !== undefined) {
          throw new Error('Unable to save workflow.')
        }

        return
      }

      if (hasVideoSource && !sourceId) {
        const message =
          'Upload/select a video in Sources first.'

        setError(message)

        if (formValues !== undefined) {
          throw new Error(message)
        }

        return
      }

      setWorking(true)
      setError(null)

      const next = await api<WorkflowRun>(
        `/workflows/${projectId}/runs`,
        {
          method: 'POST',
          body: JSON.stringify({
            workflow_id: definition.id,
            source_id: sourceId,
            execution_mode: 'fresh',
            ...(formValues !== undefined
              ? { form_values: formValues }
              : {}),
          }),
        },
      )

      setStepDisplayBaseline(null)
      setRun(next)
      setRuns(previous => [next, ...previous])
      setPage(liveLoopView ? 'nodes' : 'runs')

      setMessage(
        liveLoopView
          ? 'Workflow queued. Live loop view will display real task progress as it arrives.'
          : 'Workflow queued. You can monitor each node here.',
      )
    } catch (err) {
      setError(errorMessage(err))

      if (formValues !== undefined) {
        throw err
      }
    } finally {
      startInProgress.current = false
      setWorking(false)
    }
  }

  const executeStepInternal = async (
    nodeId: string,
    formValues?: FormValues,
  ) => {
    if (!nodes.some(node => node.id === nodeId)) {
      const message = 'The selected node no longer exists.'

      setError(message)

      if (formValues !== undefined) {
        throw new Error(message)
      }

      return
    }

    const definition = await save()
    if (!definition) {
      if (formValues !== undefined) {
        throw new Error('Unable to save workflow.')
      }

      return
    }

    const required = new Set<string>()
    const byId = new Map(nodes.map(node => [node.id, node]))

    const include = (id: string) => {
      if (required.has(id)) return
      required.add(id)

      for (const dependency of byId.get(id)?.depends_on ?? []) {
        include(dependency)
      }
    }

    include(nodeId)

    const stepNeedsVideo = nodes.some(
      node =>
        required.has(node.id) &&
        VIDEO_SOURCE_TYPES.has(node.type),
    )

    if (stepNeedsVideo && !sourceId) {
      const message =
        'Upload/select a video before testing this step.'

      setError(message)

      if (formValues !== undefined) {
        throw new Error(message)
      }

      return
    }

    setWorking(true)
    setError(null)

    try {
      const baseline = [run, ...runs]
        .filter((item): item is WorkflowRun => Boolean(item))
        .filter((item, index, items) =>
          items.findIndex(candidate => candidate.id === item.id) === index &&
          workflowIdOfRun(item) === definition.id &&
          item.source_id === sourceId,
        )
        .sort((left, right) => {
          const completed = (item: WorkflowRun) => Object.values(
            item.results,
          ).filter(result => result.state === 'completed').length

          return completed(right) - completed(left) || right.id - left.id
        })[0] ?? null

      const next = await api<WorkflowRun>(
        `/workflows/${projectId}/runs`,
        {
          method: 'POST',
          body: JSON.stringify({
            workflow_id: definition.id,
            source_id: sourceId,
            target_node_id: nodeId,
            execution_mode: 'step',
            ...(formValues !== undefined
              ? { form_values: formValues }
              : {}),
          }),
        },
      )

      setStepDisplayBaseline(
        baseline && formValues === undefined
          ? {
              stepRunId: next.id,
              targetNodeId: nodeId,
              upstreamNodeIds: [...required].filter(id => id !== nodeId),
              run: baseline,
            }
          : null,
      )
      setRun(next)

      setRuns(previous => [
        next,
        ...previous.filter(item => item.id !== next.id),
      ])

      setMessage(
        `Executing ${nodeId} with its required upstream nodes (database results reused where compatible).`,
      )
    } catch (err) {
      setError(errorMessage(err))

      if (formValues !== undefined) {
        throw err
      }
    } finally {
      setWorking(false)
    }
  }

  const start = async () => {
    if (
      activeWorkflowRun ||
      working ||
      startInProgress.current ||
      formSubmittingRef.current
    ) {
      return
    }

    if (requestForm()) {
      return
    }

    await startExecution()
  }

  const testStep = async (nodeId: string) => {
    if (
      working ||
      startInProgress.current ||
      formSubmittingRef.current
    ) {
      return
    }

    if (requestForm(nodeId)) {
      return
    }

    await executeStepInternal(nodeId)
  }

  // Inline editor submissions use the same step executor, without a modal request.
  const executeFormStep = async (nodeId: string, values: FormValues): Promise<void> => {
    if (working || startInProgress.current || formSubmittingRef.current || pendingFormRef.current) {
      throw new Error('Another workflow operation is running.')
    }
    const form = nodesRef.current.find(node => node.id === nodeId && node.type === 'core.form_trigger')
    if (!form || form.settings.enabled === false || form.depends_on.length) {
      throw new Error('Form Trigger must be enabled and must be a root node.')
    }
    formSubmittingRef.current = true
    try { await executeStepInternal(nodeId, values) }
    finally { formSubmittingRef.current = false }
  }

  const submitForm = async (
    values: FormValues,
  ): Promise<void> => {
    const pending = pendingFormRef.current

    if (!pending) {
      throw new Error('No pending form submission.')
    }

    if (
      formSubmittingRef.current ||
      startInProgress.current ||
      working
    ) {
      throw new Error(
        'Another workflow operation is running.',
      )
    }

    const current = nodesRef.current.find(
      node => node.id === pending.nodeId &&
        node.type === 'core.form_trigger',
    )

    if (
      !current ||
      current.settings.enabled === false ||
      JSON.stringify(current.settings) !==
        JSON.stringify(pending.settings)
    ) {
      throw new Error(
        'Form settings changed. Close the form and run again.',
      )
    }

    formSubmittingRef.current = true

    try {
      if (pending.targetNodeId) {
        await executeStepInternal(
          pending.targetNodeId,
          values,
        )
      } else {
        await startExecution(values)
      }

      pendingFormRef.current = null
      setPendingForm(null)
    } finally {
      formSubmittingRef.current = false
    }
  }

  const upload = async (
    event: ChangeEvent<HTMLInputElement>,
  ) => {
    const file = event.target.files?.[0]
    if (!file) return

    setWorking(true)
    setError(null)

    try {
      const data = new FormData()
      data.append('file', file)

      const source = await api<WorkflowSource>(
        `/workflows/${projectId}/sources`,
        {
          method: 'POST',
          body: data,
        },
      )

      setSources(previous => [source, ...previous])
      setWorkflowSourceId(source.id)

      setMessage(
        'Video uploaded and selected in the Source Video node.',
      )
    } catch (err) {
      setError(errorMessage(err))
    } finally {
      setWorking(false)
      event.target.value = ''
    }
  }

  const useMediaSource = async (mediaId: number) => {
    if (!mediaId) return

    setWorking(true)
    setError(null)

    try {
      const source = await api<WorkflowSource>(
        `/workflows/${projectId}/sources/from-media/${mediaId}`,
        { method: 'POST' },
      )

      setSources(previous => [source, ...previous])
      setWorkflowSourceId(source.id)

      setMessage(
        'Media Library video linked to the Source Video node.',
      )
    } catch (err) {
      setError(errorMessage(err))
    } finally {
      setWorking(false)
    }
  }

  const fetchArtifact = async (nodeId: string) => {
    if (!run) return

    setWorking(true)
    setError(null)

    try {
      const payload = await api<Record<string, unknown>>(
        `/workflows/${projectId}/runs/${run.id}/artifacts/${nodeId}`,
      )

      const blob = new Blob(
        [JSON.stringify(payload, null, 2)],
        { type: 'application/json' },
      )

      const url = URL.createObjectURL(blob)
      const anchor = document.createElement('a')

      anchor.href = url
      anchor.download = `${nodeId}_${run.id}.json`
      anchor.click()

      window.setTimeout(() => URL.revokeObjectURL(url), 10000)
    } catch (err) {
      setError(errorMessage(err))
    } finally {
      setWorking(false)
    }
  }

  const downloadVideo = async () => {
    if (!run) return

    setWorking(true)
    setError(null)

    try {
      const base =
        import.meta.env.VITE_API_URL ??
        'http://127.0.0.1:8000/api/v1'

      const response = await fetch(
        `${base}/workflows/${projectId}/runs/${run.id}/video`,
        {
          credentials: 'include',
        },
      )

      if (!response.ok) {
        throw Error(`Video unavailable (HTTP ${response.status})`)
      }

      const url = URL.createObjectURL(
        await response.blob(),
      )

      const anchor = document.createElement('a')
      anchor.href = url
      anchor.download = `cliptora_run_${run.id}.mp4`
      anchor.click()

      window.setTimeout(() => URL.revokeObjectURL(url), 10000)
    } catch (err) {
      setError(errorMessage(err))
    } finally {
      setWorking(false)
    }
  }

  const applyCutPlan = async () => {
    if (!run || run.state !== 'completed') return

    const source = sources.find(
      item => item.id === run.source_id,
    )

    if (!source) {
      setError('This run has no video source.')
      return
    }

    const mediaMatches = useEditor.getState().media.filter(
      media =>
        media.kind === 'video' &&
        (
          source.media_id
            ? media.id === source.media_id
            : mediaName(media).toLowerCase() ===
              source.filename.toLowerCase()
        ),
    )

    if (mediaMatches.length !== 1) {
      setError(
        'Import the SAME video into Media Library first (with same filename), then retry. Found ' +
          mediaMatches.length +
          ' matches.',
      )

      return
    }

    const cutNode = Object.entries(run.results ?? {}).find(
      ([, value]) =>
        value.type === 'timeline.cut_plan' &&
        value.state === 'completed',
    )

    if (!cutNode) {
      setError('No completed cut plan in this run')
      return
    }

    if (
      !window.confirm(
        'Add the proposed highlights as NEW Timeline clips? Existing Timeline clips are not deleted.',
      )
    ) {
      return
    }

    setWorking(true)
    setError(null)

    try {
      const artifact = await api<{
        cut_plan: Array<{
          source_start: number
          source_end: number
          timeline_start: number
          duration: number
        }>
      }>(
        `/workflows/${projectId}/runs/${run.id}/artifacts/${cutNode[0]}`,
      )

      const plans = artifact.cut_plan

      if (!Array.isArray(plans) || plans.length === 0) {
        throw Error('Cut plan is empty')
      }

      const media = mediaMatches[0]
      const measure = await probeMediaDuration(media)

      if (measure.measured) {
        useEditor.getState().setMediaDuration(
          media.id,
          measure.duration,
        )
      }

      const before = useEditor.getState()

      const existingEnd = before.tracks.reduce(
        (max, track) =>
          Math.max(
            max,
            ...track.clips.map(
              clip => clip.start + clip.duration,
            ),
            0,
          ),
        0,
      )

      let newTrack: string | null = null
      let inserted = 0
      let offset = 0

      for (const cut of plans) {
        if (
          ![
            cut.source_start,
            cut.source_end,
            cut.duration,
          ].every(Number.isFinite) ||
          cut.duration < 0.1 ||
          cut.source_start < 0
        ) {
          continue
        }

        const state = useEditor.getState()

        const ids = new Set(
          state.tracks.flatMap(
            track => track.clips.map(clip => clip.client_id),
          ),
        )

        const added = state.addMediaClipAt(
          media,
          cut.duration,
          newTrack,
          existingEnd + offset,
          'bottom',
        )

        if (!added) break

        const updated = useEditor.getState()

        const created = updated.tracks
          .flatMap(track => track.clips)
          .find(
            clip =>
              !ids.has(clip.client_id) &&
              String(clip.media_id) === String(media.id),
          )

        if (!created) break

        if (!newTrack) {
          newTrack =
            updated.tracks.find(
              track =>
                track.clips.some(
                  clip =>
                    clip.client_id === created.client_id,
                ),
            )?.client_id ?? null
        }

        updated.patchClip(created.client_id, {
          duration: cut.duration,
          source_offset: cut.source_start,
          start: existingEnd + offset,
        })

        offset += cut.duration
        inserted++
      }

      setMessage(
        `Added ${inserted}/${plans.length} clips to Timeline. Autosave will persist them. Review and save before exporting.`,
      )

      if (inserted < plans.length) {
        setError(
          'Stopped early: layer/timeline limit or media placement rejected some clips.',
        )
      }
    } catch (err) {
      setError(errorMessage(err))
    } finally {
      setWorking(false)
    }
  }

  const cancel = async (
    runId: number = run?.id ?? 0,
  ) => {
    if (!runId) return

    try {
      const cancelledRun = await api<WorkflowRun>(
        `/workflows/${projectId}/runs/${runId}/cancel`,
        {
          method: 'POST',
        },
      )

      setRuns(previous =>
        [
          cancelledRun,
          ...previous.filter(
            item => item.id !== cancelledRun.id,
          ),
        ].sort((left, right) => right.id - left.id),
      )

      if (run?.id === cancelledRun.id) {
        setRun(cancelledRun)
      }
    } catch (err) {
      setError(errorMessage(err))
    }
  }

  const retry = async () => {
    if (!run) return

    try {
      const next = await api<WorkflowRun>(
        `/workflows/${projectId}/runs/${run.id}/retry`,
        {
          method: 'POST',
        },
      )

      setRun(next)

      setMessage(
        'Run queued again. Matching completed-node checkpoints will be reused.',
      )
    } catch (err) {
      setError(errorMessage(err))
    }
  }

  const skipWaitingInput = async (
    runId: number = run?.id ?? 0,
  ) => {
    if (!runId) return
    try {
      const next = await api<WorkflowRun>(
        `/workflows/${projectId}/runs/${runId}/skip-input`,
        { method: 'POST' },
      )
      runRef.current = next
      setRun(next)
      setRuns(previous => [
        next,
        ...previous.filter(item => item.id !== next.id),
      ].sort((left, right) => right.id - left.id))
      setMessage(`Skipped pending Telegram input for Run #${next.id}.`)
      setError(null)
    } catch (err) {
      setError(errorMessage(err))
    }
  }

  const chooseRun = (item: WorkflowRun) => {
    setRun(item)
    setPage('nodes')
    setError(null)
  }

  const dropNode = (
    event: DragEvent<HTMLDivElement>,
  ) => {
    event.preventDefault()

    const type = event.dataTransfer.getData(
      'text/cliptora-node',
    )

    if (
      type &&
      catalog.some(item => item.type === type)
    ) {
      addNode(
        type,
        flow.current?.screenToFlowPosition({
          x: event.clientX,
          y: event.clientY,
        }),
      )
    }
  }

  const exportWorkflow = () => {
    const blob = new Blob(
      [
        JSON.stringify(
          {
            schema: 'cliptora.workflow.v1',
            name,
            nodes,
          },
          null,
          2,
        ),
      ],
      {
        type: 'application/json',
      },
    )

    const url = URL.createObjectURL(blob)
    const anchor = document.createElement('a')

    anchor.href = url
    anchor.download = `${
      name.replace(/[^a-z0-9_-]+/gi, '_') || 'workflow'
    }.json`

    anchor.click()

    window.setTimeout(
      () => URL.revokeObjectURL(url),
      10000,
    )
  }

  const importWorkflow = async (
    event: ChangeEvent<HTMLInputElement>,
  ) => {
    const file = event.target.files?.[0]
    if (!file) return

    try {
      const value: unknown = JSON.parse(
        await file.text(),
      )

      if (
        !value ||
        typeof value !== 'object' ||
        !Array.isArray(
          (value as { nodes?: unknown }).nodes,
        )
      ) {
        throw Error('Invalid CLIPTORA workflow JSON')
      }

      const imported = value as {
        name?: unknown
        nodes: WorkflowNode[]
      }

      activeIdRef.current = null
      setActiveId(null)

      replaceName(
        typeof imported.name === 'string'
          ? imported.name.slice(0, 160)
          : file.name.replace(/\.json$/i, ''),
      )

      replaceNodes(imported.nodes)
      setSelectedId(imported.nodes[0]?.id ?? null)
      setSourceId(sourceIdFromNodes(imported.nodes))

      setMessage(
        'Workflow imported locally. Save to validate and persist it.',
      )
    } catch (err) {
      setError(errorMessage(err))
    } finally {
      event.target.value = ''
    }
  }

  const duplicateDefinition = async () => {
    if (!activeId) return

    setWorking(true)

    try {
      const copy = await api<WorkflowDefinition>(
        `/workflows/${projectId}/definitions/${activeId}/duplicate`,
        {
          method: 'POST',
        },
      )

      setDefinitions(previous => [copy, ...previous])
      openDefinition(copy)

      setMessage(
        'Workflow duplicated with independent version history.',
      )
    } catch (err) {
      setError(errorMessage(err))
    } finally {
      setWorking(false)
    }
  }

  const restoreVersion = async (
    version: number,
  ) => {
    if (
      !activeId ||
      !window.confirm(
        `Restore version ${version} as a new current version?`,
      )
    ) {
      return
    }

    setWorking(true)

    try {
      const restored = await api<WorkflowDefinition>(
        `/workflows/${projectId}/definitions/${activeId}/versions/${version}/restore`,
        {
          method: 'POST',
        },
      )

      setDefinitions(previous => [
        restored,
        ...previous.filter(
          item => item.id !== restored.id,
        ),
      ])

      openDefinition(restored)

      setMessage(
        `Version ${version} restored as version ${restored.version}.`,
      )
    } catch (err) {
      setError(errorMessage(err))
    } finally {
      setWorking(false)
    }
  }

  const deleteDefinition = async () => {
    if (
      !activeId ||
      !window.confirm(
        'Delete this saved workflow? Runs will remain accessible.',
      )
    ) {
      return
    }

    setWorking(true)

    try {
      await api<void>(
        `/workflows/${projectId}/definitions/${activeId}`,
        {
          method: 'DELETE',
        },
      )

      setDefinitions(previous =>
        previous.filter(
          item => item.id !== activeId,
        ),
      )

      activeIdRef.current = null
      setActiveId(null)

      setMessage(
        'Workflow deleted. Current canvas remains unsaved.',
      )
    } catch (err) {
      setError(errorMessage(err))
    } finally {
      setWorking(false)
    }
  }

  const source =
    sources.find(item => item.id === sourceId) ?? null

  const previewMedia = source?.media_id
    ? editorMedia.find(
        item => item.id === source.media_id,
      )
    : null

  const completedNodes = Object.values(
    displayedResults,
  ).filter(item => item.state === 'completed').length

  const downstream = selected
    ? nodes.filter(
        node => node.depends_on.includes(selected.id),
      )
    : []

  const waitingNodes = Math.max(
    0,
    nodes.length - completedNodes,
  )

  return {
    projectId,
    onClose,
    backTarget,
    typeCatalog,
    typeCatalogError,
    refreshTypeCatalog,
    localTypeDecision,
    checkTypeConnection,
    catalog,
    templates,
    definitions,
    sources,
    runs,
    versions,
    setVersions,
    activeId,
    setActiveId,
    name,
    setName,
    nodes,
    setNodes,
    setNodesTransient,
    replaceNodes,
    commitNodeHistory,
    undo,
    redo,
    canUndo,
    canRedo,
    editHistory,
    moveToEdit,
    selectedId,
    setSelectedId,
    jsonEditor,
    setJsonEditor,
    jsonError,
    setJsonError,
    sourceId,
    setSourceId: setWorkflowSourceId,
    run,
    activeWorkflowRun,
    displayedResults,
    setRun,
    working,
    canvasDragging,
    setCanvasDragging,
    error,
    setError,
    message,
    setMessage,
    page,
    setPage,
    autoRefresh,
    setAutoRefresh,
    liveLoopView,
    setLiveLoopView,
    nodeSearch,
    setNodeSearch,
    nodeGroup,
    setNodeGroup,
    inspectorTab,
    setInspectorTab,
    libraryOpen,
    setLibraryOpen,
    toolSearchRef,
    showToolLibrary,
    editorMedia,
    fileInput,
    importInput,
    flow,
    selected,
    selectedCatalog,
    hasVideoSource,
    groups,
    visibleCatalog,
    updateNode,
    updateSelectedSetting,
    updateSelectedSettings,
    addNode,
    removeNode,
    flowNodes,
    flowEdges,
    connect,
    applySettings,
    openDefinition,
    openTemplate,
    save,
    start,
    testStep,
    executeFormStep,
    pendingForm,
    closeForm,
    submitForm,
    upload,
    useMediaSource,
    fetchArtifact,
    downloadVideo,
    applyCutPlan,
    cancel,
    retry,
    skipWaitingInput,
    chooseRun,
    dropNode,
    exportWorkflow,
    importWorkflow,
    duplicateDefinition,
    restoreVersion,
    deleteDefinition,
    refreshRuns,
    realtimeState,
    getRunDetails,
    previewMedia,
    completedNodes,
    downstream,
    waitingNodes,
  }
}

export type WorkflowStudioState =
  ReturnType<typeof useWorkflowStudio>

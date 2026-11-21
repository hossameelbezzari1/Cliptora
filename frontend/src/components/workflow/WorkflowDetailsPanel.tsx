import { useMemo, useRef, useState, type ReactNode } from 'react'
import { Braces, Check, ChevronRight, ClipboardPaste, Copy, Download, GitBranch, Maximize2, Minimize2, Pencil, Search, Workflow as WorkflowIcon, X } from 'lucide-react'
import type { WorkflowStudioState } from './useWorkflowStudio'
import type { WorkflowNode } from './workflowTypes'
import { WorkflowToolIcon } from './WorkflowToolIcon'
import type { GhostSelection } from './WorkflowGhostExecution'

const LABEL_KEY = '__cliptora_ui_label'
const TYPED_KEY = '__cliptora_ui_target_handles'
const AGENT_PORTS = new Set(['chat_model', 'memory', 'tool'])

export type ExecutionSubNode = {
  key: string
  originId: string
  label: string
  state: string
  selection: GhostSelection
}

type TreeItem = {
  id: string
  title: string
  subtitle: string
  status?: string
  node?: WorkflowNode
  execution?: ExecutionSubNode
  children: TreeItem[]
}

function isRecord(value: unknown): value is Record<string, unknown> {
  return value !== null && typeof value === 'object' && !Array.isArray(value)
}

function runtimePath(task: ExecutionSubNode): string[] {
  const raw = task.selection.task.collection_path
  if (typeof raw !== 'string' || !raw.trim()) return []
  // Delimiters denote a hierarchy. Plain collection IDs stay as one level.
  return raw.split(/\s*(?:\/|>|→)\s*/).filter(Boolean)
}

function filterTree(item: TreeItem, needle: string): TreeItem | null {
  if (!needle) return item
  const found = `${item.title} ${item.subtitle} ${item.id} ${item.status ?? ''}`
    .toLowerCase().includes(needle)
  if (found) return item
  const children = item.children
    .map(child => filterTree(child, needle))
    .filter((child): child is TreeItem => child !== null)
  return children.length ? { ...item, children } : null
}

export function WorkflowNodesTree({
  studio, executionSubNodes, onSelectNode, onSelectExecutionSubNode,
}: {
  studio: WorkflowStudioState
  executionSubNodes: ExecutionSubNode[]
  onSelectNode: (id: string) => void
  onSelectExecutionSubNode: (selection: GhostSelection) => void
}) {
  const [search, setSearch] = useState('')
  const [collapsed, setCollapsed] = useState<Record<string, boolean>>({})
  const tree = useMemo(() => {
    const items = new Map<string, TreeItem>()
    const parentOf = new Map<string, string>()

    for (const node of studio.nodes) {
      const title = String(node.settings[LABEL_KEY] ??
        studio.catalog.find(meta => meta.type === node.type)?.label ?? node.type)
      items.set(node.id, {
        id: `node:${node.id}`, title, subtitle: node.type,
        status: String(studio.flowNodes.find(flow => flow.id === node.id)?.data.status ?? ''),
        node, children: [],
      })
    }

    // Explicit nesting, not ordinary depends_on: a dependency is usually an edge.
    for (const node of studio.nodes) {
      const explicitParent = node.settings.__cliptora_ui_parent_id ?? node.settings.parent_node_id
      if (typeof explicitParent === 'string' && explicitParent !== node.id && items.has(explicitParent)) {
        parentOf.set(node.id, explicitParent)
      }
    }
    for (const parent of studio.nodes) {
      if (parent.type !== 'ai.agent') continue
      const handles = parent.settings[TYPED_KEY]
      if (!isRecord(handles)) continue
      for (const [childId, port] of Object.entries(handles)) {
        if (!AGENT_PORTS.has(String(port)) || !parent.depends_on.includes(childId) ||
          !items.has(childId) || childId === parent.id || parentOf.has(childId)) continue
        parentOf.set(childId, parent.id)
        const child = items.get(childId)!
        child.subtitle = `${port} · ${child.subtitle}`
      }
    }

    // Prevent malformed explicit parent chains from producing circular trees.
    for (const [childId, parentId] of [...parentOf]) {
      const visited = new Set([childId])
      let current: string | undefined = parentId
      while (current) {
        if (visited.has(current)) { parentOf.delete(childId); break }
        visited.add(current)
        current = parentOf.get(current)
      }
    }
    const roots: TreeItem[] = []
    for (const node of studio.nodes) {
      const item = items.get(node.id)!
      const parentId = parentOf.get(node.id)
      if (parentId) items.get(parentId)!.children.push(item)
      else roots.push(item)
    }

    // Execution instances are virtual leaves, grouped by collection path.
    for (const task of executionSubNodes) {
      const parent = items.get(task.originId)
      if (!parent) continue
      let location = parent
      let path = ''
      for (const segment of runtimePath(task)) {
        path += `/${segment}`
        const groupId = `runtime-group:${task.originId}:${path}`
        let group = location.children.find(child => child.id === groupId)
        if (!group) {
          group = { id: groupId, title: segment, subtitle: 'Execution group', children: [] }
          location.children.push(group)
        }
        location = group
      }
      location.children.push({
        id: `runtime:${task.key}`, title: task.label, subtitle: 'Execution sub-node',
        status: task.state, execution: task, children: [],
      })
    }
    return roots
  }, [studio.nodes, studio.catalog, studio.flowNodes, executionSubNodes])

  const needle = search.trim().toLowerCase()
  const visible = useMemo(() => tree.map(item => filterTree(item, needle))
    .filter((item): item is TreeItem => item !== null), [tree, needle])

  const renderItem = (item: TreeItem, depth: number): ReactNode => {
    const hasChildren = item.children.length > 0
    const expanded = Boolean(needle) || !collapsed[item.id]
    return (
      <div key={item.id}>
        <div className="flex min-w-0 items-center hover:bg-violet-50/70 dark:hover:bg-[#333143]"
          style={{ paddingLeft: Math.min(depth, 12) * 17 + 8 }}>
          {hasChildren ? (
            <button type="button" onClick={() => setCollapsed(previous => ({ ...previous, [item.id]: !previous[item.id] }))}
              aria-label={`${expanded ? 'Collapse' : 'Expand'} ${item.title}`}
              aria-expanded={expanded}
              className="grid size-7 shrink-0 place-items-center text-[#9296a1] hover:text-violet-600">
              <ChevronRight size={15} className={`transition-transform ${expanded ? 'rotate-90' : ''}`}/>
            </button>
          ) : <span className="block w-7 shrink-0" aria-hidden="true"/>}
          <button type="button" disabled={!item.node && !item.execution}
            onClick={() => item.node ? onSelectNode(item.node.id) : item.execution && onSelectExecutionSubNode(item.execution.selection)}
            className="flex min-w-0 flex-1 items-center gap-2 py-2.5 pr-3 text-left disabled:cursor-default">
            {item.node ? <WorkflowToolIcon type={item.node.type} size={19}/> :
              <GitBranch size={17} className="shrink-0 text-violet-500"/>}
            <span className="min-w-0 flex-1">
              <span className="block truncate text-[12px] font-semibold text-[#35363c] dark:text-white">{item.title}</span>
              <span className="block truncate text-[10px] text-[#999eab] dark:text-[#b8bec7]">{item.subtitle}</span>
            </span>
            {hasChildren && <span className="shrink-0 rounded bg-violet-50 px-1.5 text-[10px] text-violet-700 dark:bg-violet-950/40 dark:text-violet-300">{item.children.length}</span>}
            {item.status && <span className="shrink-0 text-[10px] text-[#969aa5]">{item.status}</span>}
          </button>
        </div>
        {hasChildren && expanded && <div className="border-l border-violet-100 dark:border-violet-900/40"
          style={{ marginLeft: Math.min(depth, 12) * 17 + 23 }}>
          {item.children.map(child => renderItem(child, depth + 1))}
        </div>}
      </div>
    )
  }

  return (
    <div className="mt-3">
      <div className="flex items-center justify-between gap-2">
        <h3 className="text-[12px] font-semibold text-[#30313a] dark:text-white">Workflow nodes</h3>
        <span className="text-[10px] tabular-nums text-[#8b8e99]">{studio.nodes.length} nodes</span>
      </div>
      <label className="mt-2 flex items-center gap-2 rounded-lg border border-[#e7e7ec] bg-[#fafafa] px-2.5 py-1.5 text-[#828696] dark:border-[#374151] dark:bg-[#222b37]">
        <Search size={14}/>
        <input type="search" value={search} onChange={event => setSearch(event.target.value)}
          placeholder="Find nodes and nested sub-nodes..."
          className="min-w-0 flex-1 bg-transparent text-[11px] text-[#33333b] outline-none dark:text-white"/>
      </label>
      <div className="mt-2 overflow-hidden rounded-lg border border-[#e9e9ed] dark:border-[#374151]">
        {visible.length ? visible.map(item => renderItem(item, 0)) :
          <p className="p-4 text-center text-[11px] text-[#9296a3]">No matching nodes or sub-nodes.</p>}
      </div>
      <p className="mt-2 text-[10px] text-[#8a8e99] dark:text-[#b8bec7]">
        {studio.nodes.length} saved nodes · {executionSubNodes.length} execution instances. Only nodes with children have an expand arrow.
      </p>
    </div>
  )
}

const FRAME_KEY = '__cliptora_ui_frame_id'
const labelKey = '__cliptora_ui_label'
const typedConnectionKey = '__cliptora_ui_target_handles'
const connectionKey = '__cliptora_ui_source_handles'
const edgeLabelKey = '__cliptora_ui_edge_labels'
const frameIdOf = (node: WorkflowNode): string | null =>
  typeof node.settings[FRAME_KEY] === 'string' && node.settings[FRAME_KEY]
    ? String(node.settings[FRAME_KEY]) : null
function handlesFor(node: WorkflowNode): Record<string, string> {
  const value = node.settings[connectionKey]
  return value && typeof value === 'object' && !Array.isArray(value)
    ? Object.fromEntries(Object.entries(value).filter(([, v]) => typeof v === 'string')) as Record<string, string>
    : {}
}
function edgeLabelsFor(node: WorkflowNode): Record<string, string> {
  const value = node.settings[edgeLabelKey]
  return value && typeof value === 'object' && !Array.isArray(value)
    ? Object.fromEntries(Object.entries(value).filter(([, v]) => typeof v === 'string')) as Record<string, string>
    : {}
}

type WorkflowJsonView = 'definition' | 'snapshot'
type WorkflowInspectorSection = 'overview' | 'json'
export type EditableWorkflowDefinition = { name: string; nodes: WorkflowNode[] }
type WorkflowJsonResult = {
  data: EditableWorkflowDefinition | null
  error: string
  source: 'definition' | 'snapshot' | 'nodes'
  warnings: string[]
}

const WORKFLOW_WHEN_VALUES = new Set<WorkflowNode['when']>([
  'always', 'has_video', 'has_transcript', 'ai_enabled', 'condition_true',
  'condition_false', 'route_0', 'route_1', 'route_2', 'route_3',
  'route_4', 'route_fallback',
])

/** Validate the editable save payload before updating live canvas state. */
function parseEditableWorkflowJson(
  raw: string,
  currentName: string,
  currentNodes: WorkflowNode[],
): WorkflowJsonResult {
  const fail = (error: string): WorkflowJsonResult => ({
    data: null, error, source: 'definition', warnings: [],
  })
  let decoded: unknown
  try { decoded = JSON.parse(raw) }
  catch (err) { return fail(`Invalid JSON: ${err instanceof Error ? err.message : String(err)}`) }

  const isObject = (v: unknown): v is Record<string, unknown> =>
    typeof v === 'object' && v !== null && !Array.isArray(v)
  const root = isObject(decoded) ? decoded : null
  const snapshot = root?.workflow
  const source: WorkflowJsonResult['source'] = Array.isArray(decoded)
    ? 'nodes' : isObject(snapshot) && Array.isArray(snapshot.nodes)
      ? 'snapshot' : 'definition'
  const payload = source === 'snapshot' ? snapshot as Record<string, unknown> : root
  const rawNodes = source === 'nodes' ? decoded : payload?.nodes
  if (!Array.isArray(rawNodes)) return fail('Expected { "name": "...", "nodes": [...] }, a Full Snapshot, or an array of nodes.')
  if (rawNodes.length > 100) return fail('This workflow exceeds the current 100-node limit.')
  const rawName = payload?.name
  if (rawName !== undefined && typeof rawName !== 'string') return fail('Workflow name must be a string.')
  const name = typeof rawName === 'string' ? rawName.trim() : currentName.trim()
  if (!name) return fail('Workflow name cannot be empty.')
  if (name.length > 160) return fail('Workflow name exceeds 160 characters.')

  const previousById = new Map(currentNodes.map(node => [node.id, node]))
  const nodeIds = new Set<string>()
  const nodes: WorkflowNode[] = []
  const warnings: string[] = []
  for (const [index, item] of rawNodes.entries()) {
    const n = index + 1
    if (!isObject(item)) return fail(`Node #${n} must be an object.`)
    if (typeof item.id !== 'string' || !item.id.trim()) return fail(`Node #${n} needs a nonempty string id.`)
    const id = item.id
    if (nodeIds.has(id)) return fail(`Duplicate node ID: ${id}`)
    nodeIds.add(id)
    if (typeof item.type !== 'string' || !item.type.trim()) return fail(`Node ${id}: type must be a nonempty string.`)
    if (!Array.isArray(item.depends_on) || !item.depends_on.every(dep => typeof dep === 'string')) {
      return fail(`Node ${id}: depends_on must be an array of node ID strings.`)
    }
    if (!isObject(item.settings)) return fail(`Node ${id}: settings must be a JSON object.`)
    if (item.when !== undefined &&
      (typeof item.when !== 'string' || !WORKFLOW_WHEN_VALUES.has(item.when as WorkflowNode['when']))) {
      return fail(`Node ${id}: invalid when value (${String(item.when)}).`)
    }
    if (item.retry_limit !== undefined && (!Number.isInteger(item.retry_limit) || (item.retry_limit as number) < 0)) {
      return fail(`Node ${id}: retry_limit must be a nonnegative integer.`)
    }
    if (item.cache !== undefined && typeof item.cache !== 'boolean') return fail(`Node ${id}: cache must be true or false.`)
    if (item.position !== undefined &&
      (!isObject(item.position) || typeof item.position.x !== 'number' ||
        !Number.isFinite(item.position.x) || typeof item.position.y !== 'number' || !Number.isFinite(item.position.y))) {
      return fail(`Node ${id}: position must have finite numeric x and y.`)
    }
    const previous = previousById.get(id)
    // Preserve previous locations/conditions when omitted; place new nodes separately.
    const position = isObject(item.position)
      ? item.position as WorkflowNode['position']
      : previous?.position ?? { x: 100 + index * 270, y: 100 }
    nodes.push({
      ...item,
      id,
      type: item.type,
      depends_on: [...item.depends_on] as string[],
      settings: item.settings,
      when: (item.when ?? previous?.when ?? 'always') as WorkflowNode['when'],
      position,
    } as WorkflowNode)
  }

  for (const node of nodes) {
    if (node.depends_on.includes(node.id)) return fail(`Node ${node.id} cannot depend on itself.`)
    for (const dep of node.depends_on) {
      if (!nodeIds.has(dep)) return fail(`Node ${node.id} references missing dependency: ${dep}`)
    }
    if (new Set(node.depends_on).size !== node.depends_on.length) {
      return fail(`Node ${node.id} contains duplicate dependency IDs.`)
    }
  }
  // Reject cycles, because React Flow may show them but the workflow executor cannot safely run them.
  const graph = new Map(nodes.map(node => [node.id, node.depends_on]))
  const visited = new Set<string>()
  const visiting = new Set<string>()
  const checkCycle = (id: string): boolean => {
    if (visiting.has(id)) return true
    if (visited.has(id)) return false
    visiting.add(id)
    for (const dep of graph.get(id) ?? []) {
      if (checkCycle(dep)) return true
    }
    visiting.delete(id)
    visited.add(id)
    return false
  }
  for (const node of nodes) if (checkCycle(node.id)) return fail(`Cyclic dependency detected near ${node.id}.`)

  if (source === 'snapshot') warnings.push('Full Snapshot detected: run history and derived edges will not be imported. Connections come from nodes.depends_on and settings.')
  if (source === 'nodes') warnings.push('Nodes array detected: keeping the current workflow name.')
  return { data: { name, nodes }, error: '', source, warnings }
}

function describeWorkflowDiff(previous: WorkflowNode[], next: WorkflowNode[]) {
  const old = new Map(previous.map(node => [node.id, node]))
  const newer = new Map(next.map(node => [node.id, node]))
  const added = next.filter(node => !old.has(node.id)).length
  const removed = previous.filter(node => !newer.has(node.id)).length
  const changed = next.filter(node => {
    const before = old.get(node.id)
    return before !== undefined && JSON.stringify(before) !== JSON.stringify(node)
  }).length
  return { added, removed, changed }
}

/** The JSON editor is kept mounted when switching Inspector tabs, preserving unsaved text. */
function WorkflowDetailsContent({
  studio,
  section,
  onSectionChange,
  onSelectNode,
  executionSubNodes,
  onSelectExecutionSubNode,
  onApplyDefinition,
  onEditingChange,
}: {
  studio: WorkflowStudioState
  section: WorkflowInspectorSection
  onSectionChange: (next: WorkflowInspectorSection) => void
  onSelectNode: (id: string) => void
  executionSubNodes: Array<{ key: string; originId: string; label: string; state: string; selection: GhostSelection }>
  onSelectExecutionSubNode: (selection: GhostSelection) => void
  onApplyDefinition: (definition: EditableWorkflowDefinition) => void
  onEditingChange: (editing: boolean) => void
}) {
  const [view, setView] = useState<WorkflowJsonView>('definition')
  const [editing, setEditing] = useState(false)
  const [draft, setDraft] = useState('')
  const [baseDefinition, setBaseDefinition] = useState('')
  const [query, setQuery] = useState('')
  const [feedback, setFeedback] = useState('')
  const [validation, setValidation] = useState<WorkflowJsonResult | null>(null)
  const [copied, setCopied] = useState(false)
  const editorRef = useRef<HTMLTextAreaElement>(null)
  const exportedAt = useRef(new Date().toISOString())
  const currentDefinition = studio.definitions.find(item => item.id === studio.activeId)
  const edgeCount = studio.nodes.reduce((count, node) => count + node.depends_on.length, 0)
  const agentCount = studio.nodes.filter(node => node.type === 'ai.agent').length
  const frameCount = new Set(studio.nodes.map(frameIdOf).filter(Boolean)).size

  const definitionText = useMemo(() => JSON.stringify({
    name: studio.name.trim(), nodes: studio.nodes,
  }, null, 2), [studio.name, studio.nodes])

  const snapshotText = useMemo(() => {
    if (section !== 'json' || view !== 'snapshot') return ''
    const byId = new Map(studio.nodes.map(node => [node.id, node]))
    const edges = studio.nodes.flatMap(target => {
      const typed = target.settings[typedConnectionKey]
      const agentHandles = typed && typeof typed === 'object' && !Array.isArray(typed)
        ? typed as Record<string, unknown> : {}
      const sourceHandles = handlesFor(target)
      const labels = edgeLabelsFor(target)
      return target.depends_on.map(sourceId => ({
        id: `${sourceId}:${target.id}`, source: sourceId, target: target.id,
        sourceHandle: byId.get(sourceId)?.type === 'flow.if'
          ? sourceHandles[sourceId] ?? 'true' : 'main',
        targetHandle: target.type === 'ai.agent' && typeof agentHandles[sourceId] === 'string'
          ? agentHandles[sourceId] : 'input',
        label: labels[sourceId] ?? null,
      }))
    })
    return JSON.stringify({
      schema: 'cliptora.workflow.snapshot.v1', exported_at: exportedAt.current,
      workflow: {
        id: studio.activeId, name: studio.name.trim(),
        version: currentDefinition?.version ?? null, nodes: studio.nodes, edges,
      },
      execution: { current_run: studio.run ?? null },
    }, null, 2)
  }, [section, view, studio.activeId, studio.name, studio.nodes, studio.run, currentDefinition?.version])

  const textValue = editing ? draft : view === 'definition' ? definitionText : snapshotText
  const isStale = editing && baseDefinition !== definitionText
  const matchCount = useMemo(() => {
    const search = query.trim().toLowerCase()
    if (!search) return 0
    let count = 0
    let at = 0
    const lower = textValue.toLowerCase()
    while ((at = lower.indexOf(search, at)) >= 0) { count++; at += search.length }
    return count
  }, [query, textValue])
  const startEditing = (source = definitionText) => {
    setDraft(source)
    setBaseDefinition(definitionText)
    setEditing(true)
    onEditingChange(true)
    setView('definition')
    setQuery('')
    setFeedback('')
    setValidation(null)
    setCopied(false)
  }
  const cancelEditing = () => {
    if (draft !== baseDefinition && !window.confirm('Discard your un-applied JSON changes?')) return
    setEditing(false)
    onEditingChange(false)
    setDraft('')
    setValidation(null)
    setFeedback('')
  }
  const pasteJson = async () => {
    try {
      const incoming = await navigator.clipboard.readText()
      if (!incoming.trim()) { setFeedback('Clipboard is empty.'); return }
      let formatted = incoming
      try { formatted = JSON.stringify(JSON.parse(incoming), null, 2) }
      catch { /* Keep malformed JSON for manual correction. */ }
      if (!editing) startEditing(formatted)
      else { setDraft(formatted); setValidation(null); setFeedback('Pasted. Validate before applying.'); setCopied(false) }
    } catch {
      setFeedback('Clipboard unavailable. Click Edit JSON then paste with Ctrl+V.')
    }
  }
  const copyJson = async () => {
    try {
      await navigator.clipboard.writeText(textValue)
      setCopied(true)
      setFeedback('Copied to clipboard.')
    } catch { setFeedback('Copy unavailable. Select the text and press Ctrl+C.') }
  }
  const downloadJson = () => {
    const filename = studio.name.trim().toLowerCase()
      .replace(/[^a-z0-9_-]+/g, '-').replace(/^-+|-+$/g, '').slice(0, 70)
    const blob = new Blob([textValue], { type: 'application/json;charset=utf-8' })
    const url = URL.createObjectURL(blob)
    const link = document.createElement('a')
    link.href = url
    link.download = `${filename || 'workflow'}-${editing ? 'draft' : view}.json`
    document.body.appendChild(link)
    link.click()
    link.remove()
    window.setTimeout(() => URL.revokeObjectURL(url), 1000)
  }
  const formatDraft = () => {
    try {
      setDraft(JSON.stringify(JSON.parse(draft), null, 2))
      setValidation(null)
      setFeedback('JSON formatted with 2-space indentation.')
    } catch (err) {
      setValidation(null)
      setFeedback(`Cannot format invalid JSON: ${err instanceof Error ? err.message : String(err)}`)
    }
  }
  const resetDraft = () => {
    if (draft !== definitionText && !window.confirm('Replace editor contents with the current workflow JSON?')) return
    setDraft(definitionText)
    setBaseDefinition(definitionText)
    setValidation(null)
    setFeedback('Reloaded current workflow JSON.')
  }
  const validateDraft = (): WorkflowJsonResult => {
    const result = parseEditableWorkflowJson(draft, studio.name, studio.nodes)
    setValidation(result)
    setFeedback(result.error || `Valid: ${result.data?.nodes.length ?? 0} nodes, ${result.data?.nodes.reduce((n, node) => n + node.depends_on.length, 0) ?? 0} connections.`)
    return result
  }
  const applyDraft = () => {
    if (studio.working) { setFeedback('A workflow operation is running. Retry when it finishes.'); return }
    if (isStale) { setFeedback('The live workflow changed while editing. Copy your draft, then cancel and reopen Edit JSON.'); return }
    const result = validateDraft()
    if (!result.data) return
    const diff = describeWorkflowDiff(studio.nodes, result.data.nodes)
    const renamed = result.data.name !== studio.name.trim()
    const changed = diff.added + diff.removed + diff.changed > 0 || renamed
    if (!changed) {
      setFeedback('No changes to apply.')
      return
    }
    if (!window.confirm(
      `Apply JSON to the current workflow?\n\n` +
      `Added: ${diff.added}  Removed: ${diff.removed}  Updated: ${diff.changed}` +
      `${renamed ? '\nWorkflow name will change.' : ''}\n\n` +
      `This updates the live canvas and may be automatically saved. You can undo node changes with Ctrl+Z.`,
    )) return
    onApplyDefinition(result.data)
    setEditing(false)
    onEditingChange(false)
    setDraft('')
    setValidation(null)
    setFeedback('JSON applied to canvas. The workflow autosave may persist these changes.')
  }
  const findNext = () => {
    const editor = editorRef.current
    const search = query.trim()
    if (!editor || !search) return
    const lower = textValue.toLowerCase()
    let index = lower.indexOf(search.toLowerCase(), editor.selectionEnd)
    if (index < 0) index = lower.indexOf(search.toLowerCase())
    if (index < 0) { setFeedback('No matches found.'); return }
    editor.focus()
    editor.setSelectionRange(index, index + search.length)
    const line = textValue.slice(0, index).split('\n').length - 1
    editor.scrollTop = Math.max(0, line * 19 - editor.clientHeight / 3)
  }

  return (
    <div className="flex min-h-0 flex-1 flex-col">
      <div className="flex shrink-0 gap-1 border-b border-[#ececf0] px-3 py-1.5 dark:border-[#374151]">
        {([
          ['overview', 'Overview', WorkflowIcon],
          ['json', 'JSON Editor', Braces],
        ] as const).map(([key, title, Icon]) => (
          <button key={key} type="button" onClick={() => onSectionChange(key)}
            aria-pressed={section === key}
            className={`inline-flex items-center gap-1.5 rounded-lg px-2.5 py-1.5 text-[11px] font-semibold transition-colors ${section === key
              ? 'bg-violet-50 text-violet-700 dark:bg-violet-950/40 dark:text-violet-300'
              : 'text-[#6b7280] hover:bg-[#f5f5f7] dark:text-[#b8bec7] dark:hover:bg-[#303744]'}`}>
            <Icon size={14}/>{title}{editing && key === 'json' && <span className="ml-1 size-1.5 rounded-full bg-amber-500"/>}
          </button>
        ))}
      </div>

      {section === 'overview' ? (
        <div className="min-h-0 flex-1 overflow-y-auto px-4 pb-4 pt-3 [scrollbar-width:thin]">
          <div className="flex items-start gap-3 rounded-xl border border-[#e9e9ec] bg-[#fafafa] p-3 dark:border-[#374151] dark:bg-[#242832]">
            <span className="grid size-9 shrink-0 place-items-center rounded-xl bg-violet-100 text-violet-700 dark:bg-violet-950/50 dark:text-violet-300"><WorkflowIcon size={20}/></span>
            <div className="min-w-0 flex-1">
              <p className="break-words text-[13px] font-semibold text-[#25252c] dark:text-white">{studio.name || 'Untitled workflow'}</p>
              <p className="mt-1 text-[11px] text-[#777e8d] dark:text-[#afb7c5]">ID: {studio.activeId ?? 'Unsaved'} · v{currentDefinition?.version ?? '—'}</p>
            </div>
          </div>
          <div className="mt-3 grid grid-cols-4 gap-1.5">
            {([
              ['Nodes', studio.nodes.length], ['Edges', edgeCount],
              ['Agents', agentCount], ['Frames', frameCount],
            ] as const).map(([label, value]) => (
              <div key={label} className="rounded-lg border border-[#ececf0] bg-white px-2 py-2 dark:border-[#374151] dark:bg-[#242832]">
                <p className="text-[15px] font-semibold tabular-nums text-[#282833] dark:text-white">{value}</p>
                <p className="text-[10px] text-[#818492] dark:text-[#b8bec7]">{label}</p>
              </div>
            ))}
          </div>
          <div className="mt-3 flex items-center justify-between rounded-lg border border-[#e9e9ee] px-3 py-2 dark:border-[#374151]">
            <span className="text-[11px] font-semibold text-[#33343b] dark:text-white">Execution</span>
            <span className="rounded-md bg-[#f4f4f6] px-2 py-1 text-[10px] text-[#666a76] dark:bg-[#303744] dark:text-[#c9cfda]">{studio.run?.state ?? 'No active run'}</span>
          </div>
          <WorkflowNodesTree studio={studio} executionSubNodes={executionSubNodes}
            onSelectNode={onSelectNode} onSelectExecutionSubNode={onSelectExecutionSubNode}/>

        </div>
      ) : (
        <div className="flex min-h-0 flex-1 flex-col gap-2 p-2.5">
          <div className="flex shrink-0 items-center justify-between gap-1.5">
            <div className="inline-flex min-w-0 shrink-0 rounded-lg bg-[#f4f4f6] p-0.5 dark:bg-[#252a35]">
              {([
                ['definition', 'Definition'], ['snapshot', 'Snapshot'],
              ] as const).map(([key, label]) => (
                <button key={key} type="button" disabled={editing && key !== 'definition'} aria-pressed={view === key}
                  onClick={() => { setView(key); setFeedback(''); setCopied(false); setQuery('') }}
                  className={`rounded-md px-2 py-1 text-[10px] font-semibold disabled:opacity-35 ${view === key
                    ? 'bg-white text-violet-700 shadow-sm dark:bg-[#424153] dark:text-violet-300'
                    : 'text-[#7e8290] dark:text-[#b8bec7]'}`}>{label}</button>
              ))}
            </div>
            <span className="min-w-0 shrink-0 truncate text-[10px] tabular-nums text-[#9a9da6]">{(textValue.length / 1024).toFixed(1)} KB</span>
            <button type="button" disabled={studio.working || editing} onClick={() => startEditing()}
              title="Edit the workflow definition JSON"
              className="ml-auto inline-flex shrink-0 items-center gap-1 rounded-lg bg-violet-50 px-2 py-1.5 text-[11px] font-semibold text-violet-700 hover:bg-violet-100 disabled:opacity-40 dark:bg-violet-950/50 dark:text-violet-300">
              <Pencil size={13}/> {editing ? 'Editing' : 'Edit JSON'}
            </button>
          </div>
          <div className="flex shrink-0 items-center gap-1.5">
            <button type="button" onClick={() => { void copyJson() }}
              className="inline-flex min-w-0 flex-1 items-center justify-center gap-1 rounded-lg border border-[#e3e4ea] px-1.5 py-1.5 text-[11px] font-medium text-[#424552] hover:bg-[#f7f7fa] dark:border-[#374151] dark:text-white dark:hover:bg-[#303744]">
              {copied ? <Check size={13}/> : <Copy size={13}/>} Copy
            </button>
            <button type="button" onClick={() => { void pasteJson() }}
              className="inline-flex min-w-0 flex-1 items-center justify-center gap-1 rounded-lg border border-[#e3e4ea] px-1.5 py-1.5 text-[11px] font-medium text-[#424552] hover:bg-[#f7f7fa] dark:border-[#374151] dark:text-white dark:hover:bg-[#303744]">
              <ClipboardPaste size={13}/> Paste
            </button>
            <button type="button" onClick={downloadJson}
              className="inline-flex min-w-0 flex-1 items-center justify-center gap-1 rounded-lg border border-[#e3e4ea] px-1.5 py-1.5 text-[11px] font-medium text-[#424552] hover:bg-[#f7f7fa] dark:border-[#374151] dark:text-white dark:hover:bg-[#303744]">
              <Download size={13}/> Export
            </button>
          </div>
          <div className="flex shrink-0 items-center gap-1.5">
            <label className="flex min-w-0 flex-1 items-center gap-2 rounded-lg border border-[#e3e4ea] bg-[#fbfbfd] px-2.5 py-1.5 text-[#828696] dark:border-[#374151] dark:bg-[#242832]">
              <Search size={13}/>
              <input type="search" value={query} onChange={event => setQuery(event.target.value)}
                onKeyDown={event => { if (event.key === 'Enter') { event.preventDefault(); findNext() } }}
                placeholder="Find in JSON..." className="min-w-0 flex-1 bg-transparent text-[11px] text-[#343844] outline-none dark:text-white"/>
            </label>
            {query.trim() && <span className="shrink-0 text-[10px] text-[#8b8e99]">{matchCount}</span>}
            <button type="button" disabled={!query.trim() || !matchCount} onClick={findNext} title="Find next match"
              className="grid size-7 shrink-0 place-items-center rounded-lg border border-[#e3e4ea] text-[#525a68] hover:bg-[#f6f6fa] disabled:opacity-30 dark:border-[#374151] dark:text-white">
              <ChevronRight size={15}/>
            </button>
          </div>
          {editing && isStale && <p role="alert" className="rounded-md bg-amber-50 px-2 py-1.5 text-[10px] text-amber-700 dark:bg-amber-950/40 dark:text-amber-300">
            Live workflow changed while editing. Copy your draft before restarting; Apply is disabled to prevent overwriting it.
          </p>}
          <div className="relative min-h-0 flex-1 overflow-hidden rounded-lg border border-[#e5e7eb] bg-[#fafbfc] dark:border-[#374151] dark:bg-[#161d29]">
            <textarea ref={editorRef} readOnly={!editing} spellCheck={false} value={textValue}
              onChange={event => { if (editing) { setDraft(event.target.value); setValidation(null); setFeedback(''); setCopied(false) } }}
              aria-label={editing ? 'Edit complete workflow definition JSON' : 'Complete workflow JSON'}
              className={`block h-full min-h-0 w-full resize-none overflow-auto bg-transparent p-3 font-mono text-[11px] leading-[19px] text-[#303949] outline-none [scrollbar-width:thin] dark:text-[#dbe0eb] ${editing ? 'focus:ring-1 focus:ring-inset focus:ring-violet-400' : 'cursor-text'}`}/>
          </div>
          {editing && <div className="flex shrink-0 items-center justify-between gap-1.5">
            <div className="flex items-center gap-1">
              <button type="button" onClick={formatDraft}
                title="Format and indent pasted JSON" className="rounded-md px-1.5 py-1.5 text-[10px] text-[#7a7e8a] hover:bg-[#f5f5f7] dark:text-[#b8bec7]">Format</button>
              <button type="button" onClick={resetDraft}
                title="Reload current workflow data" className="rounded-md px-1.5 py-1.5 text-[10px] text-[#7a7e8a] hover:bg-[#f5f5f7] dark:text-[#b8bec7]">Reset</button>
            </div>
            <div className="ml-auto flex items-center gap-1.5">
              <button type="button" onClick={cancelEditing} className="rounded-lg border border-[#e0e1e6] px-2.5 py-1.5 text-[11px] font-semibold text-[#535966] dark:border-[#374151] dark:text-white">Cancel</button>
              <button type="button" onClick={validateDraft} className="rounded-lg border border-violet-200 px-2.5 py-1.5 text-[11px] font-semibold text-violet-700 hover:bg-violet-50 dark:border-violet-800 dark:text-violet-300">Validate</button>
              <button type="button" disabled={isStale || studio.working} onClick={applyDraft}
                className="rounded-lg bg-violet-600 px-3 py-1.5 text-[11px] font-semibold text-white hover:bg-violet-700 disabled:opacity-40">Apply JSON</button>
            </div>
          </div>}
          {(feedback || validation?.warnings.length) ? <p role="status" className={`shrink-0 whitespace-pre-wrap break-words rounded-md px-2 py-1.5 text-[10px] leading-4 ${validation?.error
            ? 'bg-rose-50 text-rose-700 dark:bg-rose-950/40 dark:text-rose-300'
            : 'bg-violet-50 text-[#5f5771] dark:bg-[#252535] dark:text-[#d3cbe5]'}`}>
            {feedback}{validation?.warnings.length ? `\n${validation.warnings.join('\n')}` : ''}
          </p> : <p className="shrink-0 px-1 text-[10px] leading-4 text-[#8a8e99] dark:text-[#b8bec7]">
            {editing ? 'Paste JSON from ChatGPT. Validate before Apply. Live canvas is unchanged until Apply.'
              : view === 'definition' ? 'Editable save payload: name + nodes. Credentials may be present.'
                : 'Snapshot includes connections and current run; derived fields are read-only.'}
          </p>}
        </div>
      )}
    </div>
  )
}


type WorkflowDetailsPanelProps = {
  studio: WorkflowStudioState
  expanded: boolean
  onToggleExpanded: () => void
  onClose: () => void
  onEditingChange: (editing: boolean) => void
  onApplyDefinition: (definition: EditableWorkflowDefinition) => void
  executionSubNodes: Array<{ key: string; originId: string; label: string; state: string; selection: GhostSelection }>
  onSelectExecutionSubNode: (selection: GhostSelection) => void
  onSelectNode: (id: string) => void
}

export function WorkflowDetailsPanel({
  studio, expanded, onToggleExpanded, onClose, onEditingChange, onApplyDefinition,
  executionSubNodes, onSelectExecutionSubNode, onSelectNode,
}: WorkflowDetailsPanelProps) {
  const [section, setSection] = useState<WorkflowInspectorSection>('overview')
  return (
    <aside
      aria-label="Workflow Details panel"
      className="nodrag nopan absolute inset-y-0 right-0 z-[75] flex flex-col border-l border-[#e5e5e7] bg-white shadow-[-8px_0_28px_rgba(0,0,0,0.06)] dark:border-[#374151] dark:bg-cl-dark-panel"
      style={{ width: expanded ? 'min(920px, calc(100% - 90px))' : 'min(508px, calc(100% - 90px))' }}
      onPointerDown={event => event.stopPropagation()}
    >
      <div className="flex h-14 shrink-0 items-center justify-between border-b border-[#eeeeef] px-4 dark:border-[#374151]">
        <h2 className="text-[16px] font-semibold text-[#252525] dark:text-white">Workflow Details</h2>
        <div className="flex items-center gap-1">
          <button type="button" title={expanded ? 'Restore Workflow Details' : 'Expand Workflow Details'}
            aria-label={expanded ? 'Restore Workflow Details' : 'Expand Workflow Details'}
            onClick={onToggleExpanded}
            className="grid size-8 place-items-center rounded-lg text-[#666] hover:bg-[#f5f5f5] dark:text-[#b8bec7] dark:hover:bg-[#303744]">
            {expanded ? <Minimize2 size={17}/> : <Maximize2 size={17}/>}
          </button>
          <button type="button" title="Close Workflow Details" aria-label="Close Workflow Details"
            onClick={onClose}
            className="grid size-8 place-items-center rounded-lg text-[#666] hover:bg-[#f5f5f5] dark:text-[#b8bec7] dark:hover:bg-[#303744]">
            <X size={19}/>
          </button>
        </div>
      </div>
      <div className="flex min-h-0 flex-1 flex-col">
        <WorkflowDetailsContent studio={studio} section={section} onSectionChange={setSection}
          onEditingChange={onEditingChange} onApplyDefinition={onApplyDefinition}
          executionSubNodes={executionSubNodes} onSelectExecutionSubNode={onSelectExecutionSubNode}
          onSelectNode={onSelectNode}/>
      </div>
    </aside>
  )
}

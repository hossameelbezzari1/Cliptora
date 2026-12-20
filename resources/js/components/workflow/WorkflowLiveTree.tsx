
import { useMemo, useState } from 'react'
import {
  Activity,
  AlertCircle,
  Check,
  CheckCircle2,
  ChevronDown,
  ChevronRight,
  Circle,
  CirclePlay,
  Clock3,
  Database,
  ListChecks,
  LoaderCircle,
  Workflow,
} from 'lucide-react'

type Status = 'done' | 'running' | 'failed' | 'waiting'

type Task = {
  key: string
  label: string
  status: Status
  index: number
  records?: number
}

type TreeNode = {
  id: string
  label: string
  status: Status
  records?: number
  tasks: Task[]
  progress?: {
    done: number
    total: number
  }
}

type Props = {
  nodes: unknown
  flowNodes: unknown
  ghostNodes?: unknown
  catalog?: unknown
  run?: unknown
  onSelectNode?: (id: string) => void
  className?: string
}

type Dict = Record<string, unknown>

function object(value: unknown): Dict {
  return value !== null &&
    typeof value === 'object' &&
    !Array.isArray(value)
    ? value as Dict
    : {}
}

function array(value: unknown): unknown[] {
  return Array.isArray(value) ? value : []
}

function str(value: unknown): string {
  return typeof value === 'string' ? value : ''
}

function number(value: unknown): number | undefined {
  if (typeof value === 'number' && Number.isFinite(value)) {
    return value
  }
  return undefined
}

function status(value: unknown): Status {
  const raw = str(value).toLowerCase()

  if ([
    'done', 'completed', 'complete',
    'success', 'succeeded', 'recorded',
    'cached', 'skipped',
  ].includes(raw)) return 'done'

  if ([
    'running', 'processing', 'active',
    'executing', 'in_progress',
  ].includes(raw)) return 'running'

  if ([
    'failed', 'error', 'cancelled',
    'canceled', 'timeout',
  ].includes(raw)) return 'failed'

  return 'waiting'
}

function recordCount(value: unknown): number | undefined {
  if (Array.isArray(value)) return value.length

  const data = object(value)

  for (const key of [
    'record_count',
    'records_count',
    'recordsCount',
    'item_count',
    'items_count',
  ]) {
    const result = number(data[key])
    if (result !== undefined) return result
  }

  for (const key of ['records', 'items', 'rows']) {
    const result = data[key]
    if (Array.isArray(result)) return result.length
    if (typeof result === 'number') return result
  }

  return undefined
}

function resultRecords(value: unknown): number | undefined {
  const data = object(value)

  const direct = recordCount(value)
  if (direct !== undefined) return direct

  for (const key of ['output', 'data', 'result']) {
    const nested = recordCount(data[key])
    if (nested !== undefined) return nested
  }

  return undefined
}

function parseGhostTasks(value: unknown): Map<string, Task[]> {
  const groups = new Map<string, Task[]>()
  const seen = new Set<string>()

  for (const raw of array(value)) {
    const ghost = object(raw)
    const data = object(ghost.data)
    const task = object(data.task)

    const originId = str(data.originId)
    if (!originId || !Object.keys(task).length) continue

    const index = number(task.index)
    if (index === undefined) continue

    // Recorded output shadows are not independent executions.
    const state = status(task.state ?? task.status)
    const path = str(task.collection_path)

    const key = [
      originId,
      path,
      index,
    ].join('::')

    if (seen.has(key)) continue
    seen.add(key)

    const label =
      str(task.label) ||
      str(task.name) ||
      (path
        ? path.split(/[/.]/).filter(Boolean).pop() || ''
        : '') ||
      `Segment ${index + 1}`

    const records = resultRecords(
      task.result ?? task.output ?? task.data,
    )

    const item: Task = {
      key,
      index,
      label,
      status: state,
      records,
    }

    const previous = groups.get(originId) ?? []
    previous.push(item)
    groups.set(originId, previous)
  }

  for (const [id, tasks] of groups) {
    tasks.sort((a, b) => a.index - b.index)
    groups.set(id, tasks)
  }

  return groups
}

function StateIcon({
  value,
  size = 17,
}: {
  value: Status
  size?: number
}) {
  if (value === 'done') {
    return (
      <CheckCircle2
        size={size}
        className="shrink-0 text-emerald-500"
        fill="currentColor"
        stroke="white"
        strokeWidth={2.4}
      />
    )
  }

  if (value === 'running') {
    return (
      <LoaderCircle
        size={size}
        className="shrink-0 animate-spin text-violet-600 dark:text-violet-400"
      />
    )
  }

  if (value === 'failed') {
    return (
      <AlertCircle
        size={size}
        className="shrink-0 text-rose-500"
      />
    )
  }

  return (
    <CirclePlay
      size={size}
      className="shrink-0 text-slate-400 dark:text-slate-500"
    />
  )
}

function countLabel(count: number): string {
  return `${count.toLocaleString('en-US')} ${count === 1 ? 'record' : 'records'}`
}

export function WorkflowLiveTree({
  nodes,
  flowNodes,
  ghostNodes,
  catalog,
  run,
  onSelectNode,
  className = '',
}: Props) {
  const [collapsed, setCollapsed] = useState(false)

  const [expanded, setExpanded] = useState<
    Record<string, boolean>
  >({})

  const runData = object(run)
  const runId = String(runData.id ?? '')
  const runState = status(runData.state)

  const tree = useMemo<TreeNode[]>(() => {
    const definitions = new Map<string, string>()

    for (const raw of array(catalog)) {
      const item = object(raw)
      const type = str(item.type)
      if (type) definitions.set(type, str(item.label))
    }

    const visual = new Map<string, Dict>()

    for (const raw of array(flowNodes)) {
      const item = object(raw)
      const id = str(item.id)
      if (id) visual.set(id, object(item.data))
    }

    const results = object(runData.results)
    const tasksByNode = parseGhostTasks(ghostNodes)

    return array(nodes).map(raw => {
      const node = object(raw)
      const id = str(node.id)
      const type = str(node.type)
      const settings = object(node.settings)
      const visualData = visual.get(id) ?? {}
      const result = results[id]

      const label =
        str(settings.__cliptora_ui_label) ||
        definitions.get(type) ||
        type ||
        id

      const tasks = tasksByNode.get(id) ?? []

      const state = status(
        visualData.status ??
        object(result).status ??
        object(result).state,
      )

      const completedTasks = tasks.filter(
        task => task.status === 'done',
      ).length

      const runningTasks = tasks.filter(
        task => task.status === 'running',
      ).length

      const failedTasks = tasks.filter(
        task => task.status === 'failed',
      ).length

      const overallState: Status =
        state === 'failed' || failedTasks > 0
          ? 'failed'
          : state === 'running' || runningTasks > 0
            ? 'running'
            : state === 'done'
              ? 'done'
              : state === 'waiting' &&
                  tasks.length > 0 &&
                  completedTasks === tasks.length
                ? 'done'
                : state

      let records = resultRecords(result)

      if (records === undefined) {
        const meta = str(visualData.meta)
        const match = meta.match(
          /(\d[\d,]*)\s+(records?|items?)/i,
        )

        if (match) {
          records = Number(match[1].replace(/,/g, ''))
        }
      }

      const progress = tasks.length
        ? {
            done: completedTasks,
            total: tasks.length,
          }
        : undefined

      return {
        id,
        label,
        status: overallState,
        records,
        tasks,
        progress,
      }
    }).filter(node => Boolean(node.id))
  }, [nodes, flowNodes, ghostNodes, catalog, run])

  const doneCount = tree.filter(
    node => node.status === 'done',
  ).length

  const failed = tree.some(node => node.status === 'failed')
  const running = tree.some(node => node.status === 'running')

  const workflowStatus: Status =
    failed
      ? 'failed'
      : running || runState === 'running'
        ? 'running'
        : tree.length > 0 && doneCount === tree.length
          ? 'done'
          : 'waiting'

  const isExpanded = (id: string, defaultValue: boolean) =>
    expanded[`${runId}:${id}`] ?? defaultValue

  const toggle = (id: string, current: boolean) => {
    const key = `${runId}:${id}`

    setExpanded(previous => ({
      ...previous,
      [key]: !current,
    }))
  }

  return (
    <aside
      className={[
        'nodrag nopan nowheel',
        'max-w-[calc(100vw-32px)] overflow-hidden',
        'border border-slate-200/80 bg-white/95',
        'shadow-[0_6px_20px_rgba(15,23,42,0.09)] backdrop-blur-xl',
        'transition-[width,border-radius] duration-200',
        collapsed
          ? 'w-[184px] rounded-xl'
          : 'w-[272px] rounded-2xl',
        'dark:border-slate-700',
        'dark:bg-slate-900/95',
        className,
      ].join(' ')}
      aria-label="Live workflow execution tree"
      onPointerDown={event => event.stopPropagation()}
      onWheel={event => event.stopPropagation()}
    >
      <div
        className="flex min-h-11 items-center gap-2 px-3 py-2.5"
      >
        <button
          type="button"
          className="flex min-w-0 flex-1 items-center gap-2 rounded-lg text-left outline-none focus-visible:ring-2 focus-visible:ring-violet-500/60"
          onClick={() => setCollapsed(value => !value)}
          aria-expanded={!collapsed}
          aria-controls="workflow-live-tree-content"
        >
          {collapsed
            ? <ChevronRight size={15} />
            : <ChevronDown size={15} />}

          <Workflow
            size={17}
            className="text-slate-700 dark:text-slate-200"
          />

          <span className="min-w-0 flex-1 truncate text-[13px] font-bold text-slate-900 dark:text-slate-100">
            {collapsed
              ? `${doneCount}/${tree.length} done`
              : 'Workflow run'}
          </span>
        </button>

        <StateIcon value={workflowStatus} size={16} />
      </div>

      {!collapsed && (
        <div
          id="workflow-live-tree-content"
          className="max-h-[min(48vh,440px)] overflow-y-auto border-t border-slate-100 py-2 [scrollbar-width:thin] dark:border-slate-800"
        >
          <div className="relative ml-[21px] border-l border-slate-200 dark:border-slate-700">
            {tree.map((node, index) => {
              const hasTasks = node.tasks.length > 0

              const open = isExpanded(
                node.id,
                hasTasks &&
                  (node.status === 'running' ||
                    node.status === 'failed'),
              )

              const active = node.status === 'running'

              return (
                <div
                  key={node.id}
                  className="relative"
                >
                  {active && (
                    <div
                      className="pointer-events-none absolute inset-y-0 -left-[17px] right-2 rounded-lg bg-violet-100/70 dark:bg-violet-500/15"
                    />
                  )}

                  <div
                    className="relative flex items-center gap-1 py-1 pl-1 pr-3"
                  >
                    <button
                      type="button"
                      className="grid size-5 shrink-0 place-items-center rounded text-slate-500 hover:bg-slate-100 dark:text-slate-400 dark:hover:bg-slate-800"
                      aria-label={
                        hasTasks
                          ? `${open ? 'Collapse' : 'Expand'} ${node.label}`
                          : `Select ${node.label}`
                      }
                      onClick={() => {
                        if (hasTasks) toggle(node.id, open)
                        else onSelectNode?.(node.id)
                      }}
                    >
                      {hasTasks
                        ? open
                          ? <ChevronDown size={13} />
                          : <ChevronRight size={13} />
                        : <ChevronRight size={12} />}
                    </button>

                    <button
                      type="button"
                      className="flex min-w-0 flex-1 items-center gap-2 text-left"
                      onClick={() => onSelectNode?.(node.id)}
                    >
                      <StateIcon value={node.status} />

                      <span
                        className={[
                          'min-w-0 flex-1 truncate text-[12px] font-semibold',
                          active
                            ? 'text-violet-800 dark:text-violet-300'
                            : 'text-slate-800 dark:text-slate-200',
                        ].join(' ')}
                        title={node.label}
                      >
                        {node.label}
                      </span>
                    </button>
                  </div>

                  {(node.records !== undefined ||
                    node.progress) && (
                    <div className="relative mb-1 ml-[45px] flex flex-wrap gap-1">
                      {node.records !== undefined && (
                        <span className="inline-flex items-center gap-1 rounded-md bg-slate-100 px-2 py-0.5 text-[11px] font-medium text-slate-600 dark:bg-slate-800 dark:text-slate-300">
                          <Database size={11} className="text-emerald-500" />
                          {countLabel(node.records)}
                        </span>
                      )}

                      {node.progress && (
                        <span className="inline-flex items-center gap-1 rounded-md bg-violet-50 px-2 py-0.5 text-[11px] font-semibold text-violet-700 dark:bg-violet-500/15 dark:text-violet-300">
                          <ListChecks size={11} className="text-violet-400" />
                          {node.progress.done}/{node.progress.total}
                          {' '}
                          {node.status === 'running'
                            ? 'processing'
                            : node.status === 'done'
                              ? 'completed'
                              : node.status === 'failed'
                                ? 'failed'
                                : 'waiting'}
                        </span>
                      )}
                    </div>
                  )}

                  {hasTasks && open && (
                    <div className="relative mb-1 ml-[26px] border-l border-slate-200 py-1 dark:border-slate-700">
                      {node.tasks.map(task => (
                        <div
                          key={task.key}
                          className="relative flex min-h-7 items-center gap-2 pl-4 pr-3 text-[11px]"
                        >
                          <span className="absolute left-0 top-1/2 w-3 border-t border-slate-200 dark:border-slate-700" />

                          <Circle
                            size={10}
                            fill="currentColor"
                            className="shrink-0 text-slate-400 dark:text-slate-600"
                          />

                          <span className="min-w-0 flex-1 truncate font-medium text-slate-700 dark:text-slate-300">
                            {task.label}
                          </span>

                          {task.status === 'done' && (
                            <Check
                              size={15}
                              className="shrink-0 text-emerald-500"
                            />
                          )}

                          {task.status === 'running' && (
                            <LoaderCircle
                              size={15}
                              className="shrink-0 animate-spin text-violet-600 dark:text-violet-400"
                            />
                          )}

                          {task.status === 'waiting' && (
                            <Clock3
                              size={14}
                              className="shrink-0 text-slate-400"
                            />
                          )}

                          {task.status === 'failed' && (
                            <AlertCircle
                              size={14}
                              className="shrink-0 text-rose-500"
                            />
                          )}

                          <span
                            className={[
                              'shrink-0 font-medium',
                              task.status === 'running'
                                ? 'text-violet-600 dark:text-violet-400'
                                : task.status === 'failed'
                                  ? 'text-rose-500'
                                  : 'text-slate-400',
                            ].join(' ')}
                          >
                            {task.status === 'running'
                              ? 'Running'
                              : task.status === 'failed'
                                ? 'Failed'
                                : task.status === 'waiting'
                                  ? 'Queued'
                                  : task.records !== undefined
                                    ? `(${task.records})`
                                    : ''}
                          </span>
                        </div>
                      ))}
                    </div>
                  )}

                  {index < tree.length - 1 && (
                    <div className="h-1" />
                  )}
                </div>
              )
            })}
          </div>

          {!tree.length && (
            <div className="px-4 py-6 text-center text-xs text-slate-400">
              No workflow nodes
            </div>
          )}
        </div>
      )}

      {!collapsed && (
        <div className="flex items-center justify-between border-t border-slate-100 px-3 py-2.5 text-[10px] text-slate-500 dark:border-slate-800 dark:text-slate-400">
          <span className="flex items-center gap-1.5">
            <Activity size={12} />
            {runId ? `Run #${runId}` : 'No active run'}
          </span>

          <span>
            {doneCount}/{tree.length} completed
          </span>
        </div>
      )}
    </aside>
  )
}

export default WorkflowLiveTree

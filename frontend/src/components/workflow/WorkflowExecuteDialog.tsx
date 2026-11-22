
import { useEffect, useState } from 'react'
import {
  CheckCircle2,
  ChevronDown,
  CirclePlay,
  CornerDownRight,
  Play,
  RefreshCw,
  RotateCcw,
  X,
} from 'lucide-react'

export type WorkflowExecutionMode =
  | 'fresh'
  | 'resume'
  | 'retry_failed'
  | 'from_node'

export type WorkflowExecutionRequest = {
  execution_mode: WorkflowExecutionMode
  resume_run_id?: number
  target_node_id?: string
}

export type ExecutionRunOption = {
  id: number
  state: string
  created_at: string
  workflow_id: number
  source_id: number | null
}

export type ExecutionNodeOption = {
  id: string
  label: string
}

type Props = {
  open: boolean
  working: boolean
  runs: ExecutionRunOption[]
  nodes: ExecutionNodeOption[]
  workflowId: number | null
  sourceId: number | null
  onClose: () => void
  onExecute: (
    request: WorkflowExecutionRequest
  ) => Promise<void> | void
}

const modes = [
  {
    id: 'fresh',
    title: 'Fresh Execution',
    description:
      'Execute every node from the beginning without previous run outputs.',
    Icon: CirclePlay,
  },
  {
    id: 'resume',
    title: 'Resume Last Stop',
    description:
      'Restore verified completed outputs and continue remaining nodes.',
    Icon: RotateCcw,
  },
  {
    id: 'retry_failed',
    title: 'Retry Failed',
    description:
      'Reuse valid completed outputs and retry unsuccessful nodes.',
    Icon: RefreshCw,
  },
  {
    id: 'from_node',
    title: 'Start from Node',
    description:
      'Reuse verified upstream outputs and execute from a selected node.',
    Icon: CornerDownRight,
  },
] as const

const inputClass =
  'w-full rounded-lg border border-slate-200 ' +
  'bg-white px-3 py-2 text-xs text-slate-800 ' +
  'outline-none focus:border-violet-500 ' +
  'dark:border-slate-600 dark:bg-slate-800 dark:text-white'

export function WorkflowExecuteDialog({
  open,
  working,
  runs,
  nodes,
  workflowId,
  sourceId,
  onClose,
  onExecute,
}: Props) {
  const [mode, setMode] =
    useState<WorkflowExecutionMode>('fresh')

  const [selectedRunId, setSelectedRunId] =
    useState<number | null>(null)

  const [selectedNodeId, setSelectedNodeId] =
    useState('')

  const [submitting, setSubmitting] = useState(false)
  const [error, setError] = useState('')

  const previousRuns = runs.filter(run =>
    run.workflow_id === workflowId &&
    run.source_id === sourceId &&
    ['completed', 'failed', 'cancelled'].includes(
      run.state
    )
  )

  const selectedRun = previousRuns.find(
    run => run.id === selectedRunId
  )

  useEffect(() => {
    if (!open) return

    setMode('fresh')
    setSelectedRunId(null)
    setSelectedNodeId('')
    setError('')
  }, [open])

  useEffect(() => {
    if (
      selectedRunId !== null &&
      !previousRuns.some(run => run.id === selectedRunId)
    ) {
      setSelectedRunId(null)
    }
  }, [selectedRunId, previousRuns])

  useEffect(() => {
    if (!open) return

    const onKeyDown = (event: KeyboardEvent) => {
      if (event.key === 'Escape' && !submitting) {
        onClose()
      }
    }

    window.addEventListener('keydown', onKeyDown)

    return () => {
      window.removeEventListener('keydown', onKeyDown)
    }
  }, [open, submitting, onClose])

  if (!open) return null

  const needsPreviousRun = mode !== 'fresh'
  const needsNode = mode === 'from_node'

  const canExecute =
    !working &&
    !submitting &&
    workflowId !== null &&
    nodes.length > 0 &&
    (!needsPreviousRun || selectedRun !== undefined) &&
    (!needsNode || selectedNodeId.length > 0)

  const execute = async () => {
    if (!canExecute) return

    setSubmitting(true)
    setError('')

    try {
      const request: WorkflowExecutionRequest = {
        execution_mode: mode,
      }

      if (needsPreviousRun && selectedRunId !== null) {
        request.resume_run_id = selectedRunId
      }

      if (needsNode) {
        request.target_node_id = selectedNodeId
      }

      await onExecute(request)
      onClose()
    } catch (reason) {
      setError(
        reason instanceof Error
          ? reason.message
          : 'Unable to start workflow'
      )
    } finally {
      setSubmitting(false)
    }
  }

  return (
    <div
      className="fixed inset-0 z-[10000] flex items-center justify-center bg-black/35 p-4 backdrop-blur-sm"
      onMouseDown={event => {
        if (
          event.target === event.currentTarget &&
          !submitting
        ) {
          onClose()
        }
      }}
    >
      <section
        role="dialog"
        aria-modal="true"
        aria-labelledby="cliptora-execution-title"
        className="flex w-full max-w-[560px] flex-col overflow-hidden rounded-2xl border border-slate-200 bg-white shadow-2xl dark:border-slate-700 dark:bg-[#20242c]"
      >
        <header className="flex items-start justify-between gap-3 border-b border-slate-100 px-5 py-4 dark:border-slate-700">
          <div>
            <h2
              id="cliptora-execution-title"
              className="text-base font-semibold text-slate-900 dark:text-white"
            >
              Execute Workflow
            </h2>

            <p className="mt-1 text-xs text-slate-500 dark:text-slate-400">
              Choose how CLIPTORA should execute this workflow.
            </p>
          </div>

          <button
            type="button"
            onClick={onClose}
            disabled={submitting}
            aria-label="Close"
            className="rounded-lg p-2 text-slate-500 hover:bg-slate-100 disabled:opacity-40 dark:hover:bg-slate-700"
          >
            <X size={17} />
          </button>
        </header>

        <div className="max-h-[70vh] space-y-4 overflow-y-auto p-5">
          <div className="space-y-2">
            {modes.map(item => {
              const Icon = item.Icon
              const active = mode === item.id

              return (
                <button
                  key={item.id}
                  type="button"
                  onClick={() => {
                    setMode(item.id)
                    setError('')
                  }}
                  className={
                    'flex w-full items-start gap-3 rounded-xl border p-3 text-left transition ' +
                    (active
                      ? 'border-violet-500 bg-violet-50 dark:bg-violet-950/25'
                      : 'border-slate-200 hover:border-violet-300 dark:border-slate-700 dark:hover:border-violet-700')
                  }
                >
                  <div
                    className={
                      'rounded-lg p-2 ' +
                      (active
                        ? 'bg-violet-100 text-violet-700 dark:bg-violet-900/40 dark:text-violet-300'
                        : 'bg-slate-100 text-slate-500 dark:bg-slate-700 dark:text-slate-300')
                    }
                  >
                    <Icon size={17} />
                  </div>

                  <div className="min-w-0 flex-1">
                    <p className="text-xs font-semibold text-slate-900 dark:text-white">
                      {item.title}
                    </p>

                    <p className="mt-1 text-[11px] leading-4 text-slate-500 dark:text-slate-400">
                      {item.description}
                    </p>
                  </div>

                  {active && (
                    <CheckCircle2
                      size={17}
                      className="shrink-0 text-violet-600 dark:text-violet-300"
                    />
                  )}
                </button>
              )
            })}
          </div>

          {needsPreviousRun && (
            <div className="space-y-1.5">
              <label
                htmlFor="cliptora-previous-run"
                className="text-xs font-semibold text-slate-700 dark:text-slate-200"
              >
                Previous execution
              </label>

              <div className="relative">
                <select
                  id="cliptora-previous-run"
                  value={selectedRunId ?? ''}
                  onChange={event =>
                    setSelectedRunId(
                      event.target.value
                        ? Number(event.target.value)
                        : null
                    )
                  }
                  className={`${inputClass} appearance-none pr-9`}
                >
                  <option value="">
                    Select a previous run
                  </option>

                  {previousRuns.map(run => (
                    <option key={run.id} value={run.id}>
                      #{run.id} · {run.state} · {run.created_at}
                    </option>
                  ))}
                </select>

                <ChevronDown
                  size={14}
                  className="pointer-events-none absolute right-3 top-1/2 -translate-y-1/2 text-slate-400"
                />
              </div>

              {!previousRuns.length && (
                <p className="text-[11px] text-amber-600 dark:text-amber-400">
                  No previous executions found for this workflow
                  and selected source.
                </p>
              )}
            </div>
          )}

          {needsNode && (
            <div className="space-y-1.5">
              <label
                htmlFor="cliptora-target-node"
                className="text-xs font-semibold text-slate-700 dark:text-slate-200"
              >
                Starting node
              </label>

              <select
                id="cliptora-target-node"
                value={selectedNodeId}
                onChange={event =>
                  setSelectedNodeId(event.target.value)
                }
                className={inputClass}
              >
                <option value="">
                  Select a node
                </option>

                {nodes.map(node => (
                  <option key={node.id} value={node.id}>
                    {node.label} ({node.id})
                  </option>
                ))}
              </select>
            </div>
          )}

          {error && (
            <p
              role="alert"
              className="rounded-lg bg-red-50 p-3 text-xs text-red-700 dark:bg-red-950/30 dark:text-red-300"
            >
              {error}
            </p>
          )}
        </div>

        <footer className="flex items-center justify-end gap-2 border-t border-slate-100 px-5 py-3 dark:border-slate-700">
          <button
            type="button"
            onClick={onClose}
            disabled={submitting}
            className="rounded-lg border border-slate-200 px-4 py-2 text-xs font-medium text-slate-600 hover:bg-slate-50 dark:border-slate-600 dark:text-slate-300 dark:hover:bg-slate-700"
          >
            Cancel
          </button>

          <button
            type="button"
            onClick={() => void execute()}
            disabled={!canExecute}
            className="inline-flex items-center gap-2 rounded-lg bg-violet-600 px-4 py-2 text-xs font-semibold text-white hover:bg-violet-700 disabled:cursor-not-allowed disabled:opacity-40"
          >
            <Play size={14} fill="currentColor" />
            {submitting ? 'Starting...' : 'Execute'}
          </button>
        </footer>
      </section>
    </div>
  )
}

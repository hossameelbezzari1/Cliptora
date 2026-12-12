import { useEffect, useRef, useState } from 'react'
import { createPortal } from 'react-dom'

import {
  ChevronDown,
  CirclePlay,
  CornerDownRight,
  Play,
  RefreshCw,
  RotateCcw,
  LoaderCircle,
  History,
  AlertCircle,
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
  form_values?: Record<string, unknown>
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
  mode: WorkflowExecutionMode
  working: boolean
  runs: ExecutionRunOption[]
  nodes: ExecutionNodeOption[]
  workflowId: number | null
  sourceId: number | null
  onClose: () => void
  onExecute: (
    request: WorkflowExecutionRequest,
  ) => Promise<void> | void
}

const MODE_CONFIG = {
  fresh: {
    title: 'Fresh Execution',
    description: 'Run the workflow from the beginning.',
    action: 'Execute',
    Icon: CirclePlay,
  },

  resume: {
    title: 'Resume Execution',
    description: 'Continue a previous execution.',
    action: 'Resume',
    Icon: RotateCcw,
  },

  retry_failed: {
    title: 'Retry Failed',
    description: 'Retry unsuccessful workflow nodes.',
    action: 'Retry',
    Icon: RefreshCw,
  },

  from_node: {
    title: 'Start from Node',
    description: 'Choose where execution should start.',
    action: 'Execute',
    Icon: CornerDownRight,
  },
} as const

const INPUT_CLASS = `
  h-10 w-full appearance-none
  rounded-lg border border-slate-200
  bg-white px-3 pr-9
  text-xs text-slate-800
  outline-none transition
  focus:border-violet-500
  focus:ring-2 focus:ring-violet-500/10
  disabled:cursor-not-allowed
  disabled:opacity-50
  dark:border-slate-700
  dark:bg-slate-800
  dark:text-slate-100
`

function formatDate(value: string) {
  const date = new Date(value)

  if (Number.isNaN(date.getTime())) {
    return value
  }

  return date.toLocaleString()
}

function RunState({
  state,
}: {
  state: string
}) {
  const color =
    state === 'completed'
      ? 'bg-emerald-500'
      : state === 'failed'
        ? 'bg-red-500'
        : 'bg-slate-400'

  return (
    <span
      className="
        inline-flex items-center gap-1.5
        text-[11px] capitalize
        text-slate-500 dark:text-slate-400
      "
    >
      <span
        className={`
          size-1.5 rounded-full
          ${color}
        `}
      />

      {state}
    </span>
  )
}

export function WorkflowExecuteDialog({
  open,
  mode,
  working,
  runs,
  nodes,
  workflowId,
  sourceId,
  onClose,
  onExecute,
}: Props) {
  const [selectedRunId, setSelectedRunId] =
    useState<number | null>(null)

  const [selectedNodeId, setSelectedNodeId] =
    useState('')

  const [submitting, setSubmitting] =
    useState(false)

  const [error, setError] = useState('')

  const submitLock = useRef(false)
  const dialogRef = useRef<HTMLElement>(null)

  const config = MODE_CONFIG[mode]
  const Icon = config.Icon

  const needsPreviousRun = mode !== 'fresh'
  const needsNode = mode === 'from_node'

  const previousRuns = runs
    .filter(run => {
      if (
        run.workflow_id !== workflowId ||
        run.source_id !== sourceId
      ) {
        return false
      }

      if (mode === 'retry_failed') {
        return [
          'failed',
          'cancelled',
        ].includes(run.state)
      }

      return [
        'completed',
        'failed',
        'cancelled',
      ].includes(run.state)
    })
    .sort((a, b) => b.id - a.id)

  const selectedRun =
    previousRuns.find(
      run => run.id === selectedRunId,
    ) ??
    previousRuns[0]

  const selectedNode = nodes.find(
    node => node.id === selectedNodeId,
  )

  const busy = working || submitting

  useEffect(() => {
    if (!open) return

    setSelectedRunId(null)
    setSelectedNodeId('')
    setError('')
  }, [open, mode, workflowId, sourceId])

  useEffect(() => {
    if (!open) return

    const previousFocus =
      document.activeElement instanceof HTMLElement
        ? document.activeElement
        : null

    dialogRef.current?.focus()

    return () => {
      previousFocus?.focus()
    }
  }, [open])

  useEffect(() => {
    if (!open) return

    const handleKeyDown = (
      event: KeyboardEvent,
    ) => {
      if (
        event.key === 'Escape' &&
        !submitLock.current
      ) {
        event.preventDefault()
        onClose()
        return
      }

      if (event.key !== 'Tab') return

      const elements =
        dialogRef.current?.querySelectorAll<HTMLElement>(
          [
            'button:not([disabled])',
            'select:not([disabled])',
            'input:not([disabled])',
            '[tabindex="0"]',
          ].join(','),
        )

      if (!elements?.length) {
        event.preventDefault()
        return
      }

      const first = elements[0]
      const last = elements[elements.length - 1]

      if (
        event.shiftKey &&
        (
          document.activeElement === first ||
          document.activeElement === dialogRef.current
        )
      ) {
        event.preventDefault()
        last.focus()
      } else if (
        !event.shiftKey &&
        document.activeElement === last
      ) {
        event.preventDefault()
        first.focus()
      }
    }

    document.addEventListener(
      'keydown',
      handleKeyDown,
    )

    return () => {
      document.removeEventListener(
        'keydown',
        handleKeyDown,
      )
    }
  }, [open, onClose])

  const canExecute =
    open &&
    !busy &&
    workflowId !== null &&
    nodes.length > 0 &&
    (
      !needsPreviousRun ||
      selectedRun !== undefined
    ) &&
    (
      !needsNode ||
      selectedNode !== undefined
    )

  const execute = async () => {
    if (
      !canExecute ||
      submitLock.current
    ) {
      return
    }

    submitLock.current = true

    setSubmitting(true)
    setError('')

    try {
      const request: WorkflowExecutionRequest = {
        execution_mode: mode,
      }

      if (
        needsPreviousRun &&
        selectedRun
      ) {
        request.resume_run_id =
          selectedRun.id
      }

      if (
        needsNode &&
        selectedNode
      ) {
        request.target_node_id =
          selectedNode.id
      }

      await onExecute(request)

      onClose()
    } catch (reason) {
      setError(
        reason instanceof Error
          ? reason.message
          : 'Unable to start workflow execution.',
      )
    } finally {
      submitLock.current = false
      setSubmitting(false)
    }
  }

  if (
    !open ||
    typeof document === 'undefined'
  ) {
    return null
  }

  return createPortal(
    <div
      className="
        fixed inset-0 z-[10000]
        flex items-center justify-center
        bg-black/30 p-4 backdrop-blur-sm
      "
      onMouseDown={event => {
        if (
          event.target === event.currentTarget &&
          !submitLock.current
        ) {
          onClose()
        }
      }}
    >
      <section
        ref={dialogRef}
        tabIndex={-1}
        role="dialog"
        aria-modal="true"
        aria-labelledby="execution-dialog-title"
        aria-busy={busy}
        className="
          flex w-full max-w-[390px]
          flex-col overflow-hidden
          rounded-2xl border border-slate-200
          bg-white shadow-2xl outline-none
          dark:border-slate-700
          dark:bg-[#20242c]
        "
      >
        {/* Header */}
        <header
          className="
            flex items-start gap-3
            border-b border-slate-100
            px-4 py-4
            dark:border-slate-700
          "
        >
          <div
            className="
              grid size-10 shrink-0
              place-items-center rounded-xl
              bg-violet-50 text-violet-600
              dark:bg-violet-500/10
              dark:text-violet-300
            "
          >
            <Icon
              size={20}
              strokeWidth={1.8}
            />
          </div>

          <div className="min-w-0 flex-1">
            <h2
              id="execution-dialog-title"
              className="
                text-sm font-semibold
                text-slate-900 dark:text-white
              "
            >
              {config.title}
            </h2>

            <p
              className="
                mt-1 text-[11px] leading-4
                text-slate-500
                dark:text-slate-400
              "
            >
              {config.description}
            </p>
          </div>

          <button
            type="button"
            onClick={onClose}
            disabled={submitting}
            aria-label="Close"
            className="
              grid size-7 shrink-0
              place-items-center rounded-lg
              text-slate-400
              transition hover:bg-slate-100
              hover:text-slate-700
              disabled:opacity-40
              dark:hover:bg-slate-700
              dark:hover:text-white
            "
          >
            <X size={16} />
          </button>
        </header>

        {/* Content */}
        <form
          onSubmit={event => {
            event.preventDefault()
            void execute()
          }}
        >
          <div
            className="
              max-h-[65vh] space-y-4
              overflow-y-auto p-4
            "
          >
            {/* Previous execution */}
            {needsPreviousRun && (
              <div className="space-y-2">
                <label
                  htmlFor="execution-previous-run"
                  className="
                    text-xs font-medium
                    text-slate-700
                    dark:text-slate-200
                  "
                >
                  Previous execution
                </label>

                <div className="relative">
                  <select
                    id="execution-previous-run"
                    value={selectedRun?.id ?? ''}
                    disabled={
                      busy ||
                      previousRuns.length === 0
                    }
                    onChange={event => {
                      setSelectedRunId(
                        event.target.value
                          ? Number(event.target.value)
                          : null,
                      )

                      setError('')
                    }}
                    className={INPUT_CLASS}
                  >
                    {previousRuns.length === 0 && (
                      <option value="">
                        No previous executions
                      </option>
                    )}

                    {previousRuns.map(run => (
                      <option
                        key={run.id}
                        value={run.id}
                      >
                        #{run.id} · {run.state} ·{' '}
                        {formatDate(run.created_at)}
                      </option>
                    ))}
                  </select>

                  <ChevronDown
                    size={14}
                    className="
                      pointer-events-none absolute
                      right-3 top-1/2
                      -translate-y-1/2
                      text-slate-400
                    "
                  />
                </div>

                {selectedRun && (
                  <div
                    className="
                      flex items-center
                      justify-between gap-2
                      rounded-lg bg-slate-50
                      px-3 py-2.5
                      dark:bg-slate-800/60
                    "
                  >
                    <div
                      className="
                        flex items-center gap-2
                        text-[11px] font-medium
                        text-slate-600
                        dark:text-slate-300
                      "
                    >
                      <History size={14} />

                      Run #{selectedRun.id}
                    </div>

                    <RunState
                      state={selectedRun.state}
                    />
                  </div>
                )}

                {previousRuns.length === 0 && (
                  <p
                    className="
                      flex items-start gap-1.5
                      text-[11px] leading-4
                      text-amber-600
                      dark:text-amber-400
                    "
                  >
                    <AlertCircle
                      size={13}
                      className="mt-0.5 shrink-0"
                    />

                    No eligible executions were found
                    for this workflow and source.
                  </p>
                )}
              </div>
            )}

            {/* Starting node */}
            {needsNode && (
              <div className="space-y-2">
                <label
                  htmlFor="execution-target-node"
                  className="
                    text-xs font-medium
                    text-slate-700
                    dark:text-slate-200
                  "
                >
                  Starting node
                </label>

                <div className="relative">
                  <select
                    id="execution-target-node"
                    value={selectedNodeId}
                    disabled={busy}
                    onChange={event => {
                      setSelectedNodeId(
                        event.target.value,
                      )

                      setError('')
                    }}
                    className={INPUT_CLASS}
                  >
                    <option value="">
                      Select a node
                    </option>

                    {nodes.map(node => (
                      <option
                        key={node.id}
                        value={node.id}
                      >
                        {node.label} ({node.id})
                      </option>
                    ))}
                  </select>

                  <ChevronDown
                    size={14}
                    className="
                      pointer-events-none absolute
                      right-3 top-1/2
                      -translate-y-1/2
                      text-slate-400
                    "
                  />
                </div>
              </div>
            )}

            {needsPreviousRun && (
              <p
                className="
                  text-[11px] leading-4
                  text-slate-500
                  dark:text-slate-400
                "
              >
                Uses the saved workflow version of
                the selected execution. Recent edits
                are not included.
              </p>
            )}

            {/* Error */}
            {error && (
              <div
                role="alert"
                className="
                  flex items-start gap-2
                  rounded-lg bg-red-50 p-3
                  text-xs leading-5
                  text-red-600
                  dark:bg-red-500/10
                  dark:text-red-300
                "
              >
                <AlertCircle
                  size={15}
                  className="mt-0.5 shrink-0"
                />

                <span className="min-w-0 break-words">
                  {error}
                </span>
              </div>
            )}
          </div>

          {/* Footer */}
          <footer
            className="
              flex items-center justify-end gap-2
              border-t border-slate-100
              px-4 py-3
              dark:border-slate-700
            "
          >
            <button
              type="button"
              onClick={onClose}
              disabled={submitting}
              className="
                inline-flex h-9 items-center
                justify-center rounded-lg
                border border-slate-200
                px-4 text-xs font-medium
                text-slate-600 transition
                hover:bg-slate-50
                disabled:opacity-40
                dark:border-slate-700
                dark:text-slate-300
                dark:hover:bg-slate-700
              "
            >
              Cancel
            </button>

            <button
              type="submit"
              disabled={!canExecute}
              className="
                inline-flex h-9 min-w-[90px]
                items-center justify-center gap-2
                rounded-lg bg-violet-600
                px-4 text-xs font-semibold
                text-white transition
                hover:bg-violet-700
                active:bg-violet-800
                disabled:cursor-not-allowed
                disabled:opacity-40
              "
            >
              {submitting ? (
                <LoaderCircle
                  size={14}
                  className="animate-spin"
                />
              ) : (
                <Play
                  size={13}
                  fill="currentColor"
                />
              )}

              {submitting
                ? 'Starting...'
                : config.action}
            </button>
          </footer>
        </form>
      </section>
    </div>,
    document.body,
  )
}

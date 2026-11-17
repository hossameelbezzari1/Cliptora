
import { useState } from 'react'
import type { WorkflowStudioState } from './useWorkflowStudio'
import {
  ArrowLeft,
  CheckCircle2,
  Clock3,
  Eye,
  EyeOff,
  History,
  LoaderCircle,
  Play,
  Plus,
  Save,
  Undo2,
  Redo2,
  Copy,
  XCircle,
  RotateCcw,
} from 'lucide-react'
import { btn, accent } from './workflowUI'
import { ThemeToggle } from '../common/ThemeToggle'

type RunStatus =
  | 'idle'
  | 'starting'
  | 'queued'
  | 'running'
  | 'cancelling'
  | 'completed'
  | 'failed'
  | 'cancelled'

const ACTIVE_STATES = new Set([
  'queued',
  'running',
  'cancelling',
])

function normalizeRunStatus(
  state: string | null | undefined,
): RunStatus {
  const value = String(state ?? '').toLowerCase()

  switch (value) {
    case 'queued':
    case 'pending':
    case 'waiting':
      return 'queued'

    case 'running':
    case 'in_progress':
      return 'running'

    case 'cancelling':
    case 'canceling':
      return 'cancelling'

    case 'completed':
    case 'success':
    case 'succeeded':
    case 'done':
      return 'completed'

    case 'failed':
    case 'error':
      return 'failed'

    case 'cancelled':
    case 'canceled':
    case 'stopped':
      return 'cancelled'

    default:
      return 'idle'
  }
}

const RUN_STYLES: Record<RunStatus, string> = {
  idle: accent,

  starting:
    'border border-blue-600 bg-blue-600 text-white',

  queued:
    'border border-amber-500 bg-amber-500 text-white',

  running:
    'border border-blue-600 bg-blue-600 text-white',

  cancelling:
    'border border-orange-500 bg-orange-500 text-white',

  completed:
    'border border-emerald-600 bg-emerald-600 text-white hover:bg-emerald-700',

  failed:
    'border border-red-600 bg-red-600 text-white hover:bg-red-700',

  cancelled:
    'border border-zinc-500 bg-zinc-600 text-white hover:bg-zinc-700',
}

const RUN_LABELS: Record<RunStatus, string> = {
  idle: 'Run',
  starting: 'Starting...',
  queued: 'Queued',
  running: 'Running...',
  cancelling: 'Cancelling...',
  completed: 'Completed',
  failed: 'Failed',
  cancelled: 'Cancelled',
}

function RunStatusIcon({
  status,
}: {
  status: RunStatus
}) {
  switch (status) {
    case 'starting':
    case 'running':
    case 'cancelling':
      return (
        <LoaderCircle
          size={16}
          className="shrink-0 animate-spin"
        />
      )

    case 'queued':
      return <Clock3 size={16} className="shrink-0" />

    case 'completed':
      return <CheckCircle2 size={16} className="shrink-0" />

    case 'failed':
      return <XCircle size={16} className="shrink-0" />

    case 'cancelled':
      return <RotateCcw size={16} className="shrink-0" />

    default:
      return <Play size={16} className="shrink-0" />
  }
}

export function WorkflowTopbar({
  studio,
}: {
  studio: WorkflowStudioState
}) {
  const {
    onClose,
    name,
    setName,
    run,
    runs,
    activeId,
    waitingNodes,
    completedNodes,
    liveLoopView,
    setLiveLoopView,
    showToolLibrary,
    working,
    nodes,
    start,
    save,
    page,
    setPage,
    undo,
    redo,
    canUndo,
    canRedo,
    duplicateDefinition,
    canvasDragging,
  } = studio

  const [saving, setSaving] = useState(false)

  // Find executions belonging to the current workflow.
  const workflowRuns = activeId === null
    ? []
    : runs.filter(
        item => item.workflow_id === activeId,
      )

  // Prioritize an active execution.
  const activeWorkflowRun = workflowRuns.find(
    item => ACTIVE_STATES.has(
      String(item.state).toLowerCase(),
    ),
  )

  // Find the most recent execution.
  const latestWorkflowRun = workflowRuns.length > 0
    ? [...workflowRuns].sort(
        (a, b) => Number(b.id) - Number(a.id),
      )[0]
    : undefined

  // Use the selected run as a fallback if it belongs
  // to the currently selected workflow.
  const selectedWorkflowRun =
    run && activeId !== null &&
    workflowRuns.some(item => item.id === run.id)
      ? run
      : undefined

  const displayedRun =
    activeWorkflowRun ??
    latestWorkflowRun ??
    selectedWorkflowRun

  const hasActiveRun =
    Boolean(activeWorkflowRun) ||
    Boolean(
      selectedWorkflowRun &&
      ACTIVE_STATES.has(
        String(selectedWorkflowRun.state).toLowerCase(),
      ),
    )

  const runStatus: RunStatus = working && !hasActiveRun
    ? 'starting'
    : normalizeRunStatus(displayedRun?.state)

  const runDisabled =
    working ||
    saving ||
    hasActiveRun ||
    nodes.length === 0 ||
    !name.trim()

  const runTitle = (() => {
    switch (runStatus) {
      case 'starting':
        return 'Starting workflow execution'

      case 'queued':
        return 'Execution is queued'

      case 'running':
        return 'Workflow execution is running'

      case 'cancelling':
        return 'Workflow execution is stopping'

      case 'completed':
        return 'Last execution completed. Click to run again.'

      case 'failed':
        return 'Last execution failed. Click to retry.'

      case 'cancelled':
        return 'Last execution was cancelled. Click to run again.'

      default:
        return nodes.length === 0
          ? 'Add nodes before running the workflow'
          : 'Run workflow'
    }
  })()

  const saveWorkflow = async () => {
    if (saving || working) return

    setSaving(true)

    try {
      await save()
    } finally {
      setSaving(false)
    }
  }

  return (
    <header className="relative z-20 flex h-[66px] shrink-0 items-center gap-2 border-b border-[#e5e7eb] bg-white px-3 text-[#171717] dark:border-[#374151] dark:bg-cl-dark-panel dark:text-[#f3f4f6] sm:gap-3 sm:px-5">

      {/* Back to Timeline */}
      <button
        type="button"
        onClick={onClose}
        title="Back to Timeline"
        aria-label="Back to Timeline"
        className="inline-flex h-9 shrink-0 items-center gap-2 rounded-lg px-2 text-xs font-semibold text-[#626976] hover:bg-[#f3f4f6] dark:text-[#b8bec7] dark:hover:bg-[#1f2937]"
      >
        <ArrowLeft size={17} />
        <span className="hidden lg:inline">
          Timeline
        </span>
      </button>

      <span className="hidden h-6 w-px bg-[#e5e7eb] dark:bg-[#1f2937] sm:block" />

      {/* Workflow Name */}
      <div className="flex min-w-0 flex-1 items-center gap-2 lg:flex-initial">
        <input
          aria-label="Workflow name"
          value={name}
          onChange={event => setName(event.target.value)}
          placeholder="Untitled Workflow"
          maxLength={160}
          className="h-9 w-auto min-w-[20px] max-w-[200px] [field-sizing:content] rounded-lg border border-transparent bg-transparent px-2 text-sm font-semibold text-[#171717] outline-none dark:text-[#f3f4f6]"
        />

        <span className="hidden shrink-0 rounded-md bg-[#f4f4f5] px-2 py-1 text-[10px] font-semibold text-[#71717a] dark:bg-[#1f2937] dark:text-[#b8bec7] xl:inline">
          {activeId ? `#${activeId}` : 'Draft'}
        </span>
      </div>

      {/* Execution Information */}
      <div
        className="hidden items-center gap-3 text-[11px] text-[#777] dark:text-[#b8bec7] 2xl:flex"
        aria-live="polite"
      >
        {displayedRun && (
          <span>
            Run #{displayedRun.id}
            {' · '}
            {RUN_LABELS[normalizeRunStatus(displayedRun.state)]}
          </span>
        )}

        <span className="inline-flex items-center gap-1 text-emerald-700 dark:text-emerald-300">
          <CheckCircle2 size={14} />
          {completedNodes}
        </span>

        <span className="inline-flex items-center gap-1 text-amber-700 dark:text-amber-300">
          <Clock3 size={14} />
          {waitingNodes}
        </span>
      </div>

      {/* Actions */}
      <div className="ml-auto flex shrink-0 items-center gap-1.5 sm:gap-2">

        {/* Live Loop */}
        <button
          type="button"
          aria-label={
            liveLoopView
              ? 'Turn off Live Loop view'
              : 'Turn on Live Loop view'
          }
          aria-pressed={liveLoopView}
          title={
            liveLoopView
              ? 'Live Loop is on: click to return to the normal canvas'
              : 'Show real execution iterations as temporary Ghost Nodes'
          }
          onClick={() => {
            setLiveLoopView(previous => !previous)
            setPage('nodes')
          }}
          className={`inline-flex h-9 shrink-0 items-center gap-1.5 rounded-xl border px-2.5 text-[11px] font-semibold transition-colors ${
            liveLoopView
              ? 'border-violet-300 bg-violet-50 text-violet-700 dark:border-violet-700 dark:bg-violet-950/40 dark:text-violet-200'
              : 'border-[#e5e7eb] bg-white text-[#626976] hover:bg-[#f6f4fb] dark:border-[#374151] dark:bg-cl-dark-panel dark:text-[#b8bec7]'
          }`}
        >
          {liveLoopView
            ? <Eye size={16} />
            : <EyeOff size={16} />}

          <span className="hidden md:inline">
            Live loop
          </span>

          {liveLoopView && runStatus === 'running' && (
            <span className="size-1.5 animate-pulse rounded-full bg-emerald-500" />
          )}
        </button>

        <ThemeToggle compact />

        {/* Undo / Redo */}
        <div
          className="flex shrink-0 items-center gap-1 rounded-xl border border-[#ededf0] bg-[#fafafa] p-1 dark:border-[#374151] dark:bg-[#1f2937]"
          aria-label="Workflow edit history"
        >
          <button
            type="button"
            className="grid size-8 place-items-center rounded-lg text-[#52525b] transition-colors hover:bg-white hover:text-[#18181b] disabled:cursor-not-allowed disabled:opacity-30 dark:text-[#b8bec7] dark:hover:bg-cl-dark-panel dark:hover:text-[#f3f4f6]"
            onClick={undo}
            disabled={!canUndo || working || canvasDragging}
            title="Undo (Ctrl+Z)"
            aria-label="Undo"
          >
            <Undo2 size={17} />
          </button>

          <button
            type="button"
            className="grid size-8 place-items-center rounded-lg text-[#52525b] transition-colors hover:bg-white hover:text-[#18181b] disabled:cursor-not-allowed disabled:opacity-30 dark:text-[#b8bec7] dark:hover:bg-cl-dark-panel dark:hover:text-[#f3f4f6]"
            onClick={redo}
            disabled={!canRedo || working || canvasDragging}
            title="Redo (Ctrl+Y)"
            aria-label="Redo"
          >
            <Redo2 size={17} />
          </button>
        </div>

        {/* Duplicate */}
        <button
          type="button"
          className={btn}
          onClick={() => void duplicateDefinition()}
          disabled={
            working ||
            saving ||
            canvasDragging ||
            !activeId
          }
          title={
            activeId
              ? 'Duplicate saved workflow'
              : 'Save workflow before duplicating'
          }
          aria-label="Duplicate workflow"
        >
          <Copy size={16} />
          <span className="hidden 2xl:inline">
            Duplicate
          </span>
        </button>

        {/* Add Tool */}
        <button
          type="button"
          className={`${btn} hidden lg:inline-flex`}
          onClick={showToolLibrary}
          title="Find and add a tool"
        >
          <Plus size={16} />
          Add tool
        </button>

        {/* Execution History */}
        <button
          type="button"
          className={btn}
          onClick={() =>
            setPage(
              page === 'nodes'
                ? 'runs'
                : 'nodes',
            )
          }
          title={
            page === 'nodes'
              ? 'Execution history'
              : 'Back to canvas'
          }
          aria-label="Toggle execution history"
        >
          <History size={16} />

          <span className="hidden xl:inline">
            {page === 'nodes'
              ? 'Executions'
              : 'Editor'}
          </span>
        </button>

        {/* Save */}
        <button
          type="button"
          className={btn}
          onClick={() => void saveWorkflow()}
          disabled={working || saving || !name.trim()}
          title="Save workflow"
        >
          {saving
            ? (
              <LoaderCircle
                size={16}
                className="animate-spin"
              />
            )
            : <Save size={16} />}

          <span className="hidden md:inline">
            Save
          </span>
        </button>

        {/* Dynamic Run Status Button */}
        <button
          type="button"
          onClick={() => void start()}
          disabled={runDisabled}
          title={runTitle}
          aria-label={`Workflow: ${RUN_LABELS[runStatus]}`}
          aria-busy={
            runStatus === 'starting' ||
            runStatus === 'queued' ||
            runStatus === 'running' ||
            runStatus === 'cancelling'
          }
          className={`
            relative inline-flex h-9 min-w-[112px]
            shrink-0 items-center justify-center
            gap-2 rounded-xl px-3
            text-xs font-semibold
            shadow-sm
            transition-all duration-200
            disabled:cursor-not-allowed
            disabled:opacity-75
            ${RUN_STYLES[runStatus]}
          `}
        >
          <RunStatusIcon status={runStatus} />

          <span
            className="whitespace-nowrap"
            aria-live="polite"
            aria-atomic="true"
          >
            {RUN_LABELS[runStatus]}
          </span>

          {runStatus === 'running' && (
            <span
              className="relative ml-0.5 flex size-2"
              aria-hidden="true"
            >
              <span className="absolute inline-flex size-full animate-ping rounded-full bg-white opacity-60" />
              <span className="relative inline-flex size-2 rounded-full bg-white" />
            </span>
          )}

          {runStatus === 'queued' && (
            <span className="size-1.5 animate-pulse rounded-full bg-white" />
          )}
        </button>

      </div>
    </header>
  )
}

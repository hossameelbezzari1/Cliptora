
import { useState } from 'react'
import {
  ArrowLeft,
  CheckCircle2,
  ChevronDown,
  Clock3,
  Copy,
  Eye,
  EyeOff,
  History,
  LoaderCircle,
  Play,
  Plus,
  Redo2,
  RotateCcw,
  Save,
  Undo2,
  XCircle,
} from 'lucide-react'

import type { WorkflowStudioState } from './useWorkflowStudio'
import { WorkflowExecutionLauncher } from './WorkflowExecutionLauncher'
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

const RUN_STYLES: Record<RunStatus, string> = {
  idle: accent,
  starting: 'border border-blue-600 bg-blue-600 text-white',
  queued: 'border border-amber-500 bg-amber-500 text-white',
  running: 'border border-blue-600 bg-blue-600 text-white',
  cancelling: 'border border-orange-500 bg-orange-500 text-white',
  completed:
    'border border-emerald-600 bg-emerald-600 text-white hover:bg-emerald-700',
  failed:
    'border border-red-600 bg-red-600 text-white hover:bg-red-700',
  cancelled:
    'border border-zinc-500 bg-zinc-600 text-white hover:bg-zinc-700',
}

function normalizeRunStatus(value?: string | null): RunStatus {
  switch (String(value ?? '').toLowerCase()) {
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

function RunStatusIcon({ status }: { status: RunStatus }) {
  if (
    status === 'starting' ||
    status === 'running' ||
    status === 'cancelling'
  ) {
    return <LoaderCircle size={16} className="animate-spin" />
  }

  if (status === 'queued') return <Clock3 size={16} />
  if (status === 'completed') return <CheckCircle2 size={16} />
  if (status === 'failed') return <XCircle size={16} />
  if (status === 'cancelled') return <RotateCcw size={16} />

  return <Play size={16} />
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
    working,
    nodes,
    page,
    setPage,
    liveLoopView,
    setLiveLoopView,
    showToolLibrary,
    save,
    undo,
    redo,
    canUndo,
    canRedo,
    duplicateDefinition,
    canvasDragging,
    completedNodes,
    waitingNodes,
  } = studio

  const [saving, setSaving] = useState(false)
  const [executeOpen, setExecuteOpen] = useState(false)

  const workflowRuns =
    activeId === null
      ? []
      : runs
          .filter(item => item.workflow_id === activeId)
          .sort((a, b) => b.id - a.id)

  const activeWorkflowRun = workflowRuns.find(item =>
    ACTIVE_STATES.has(String(item.state).toLowerCase()),
  )

  const selectedWorkflowRun =
    run && workflowRuns.some(item => item.id === run.id)
      ? run
      : undefined

  const latestWorkflowRun = workflowRuns[0]

  const displayedRun =
    activeWorkflowRun ??
    selectedWorkflowRun ??
    latestWorkflowRun

  const hasActiveRun = Boolean(
    activeWorkflowRun ||
    (
      selectedWorkflowRun &&
      ACTIVE_STATES.has(
        String(selectedWorkflowRun.state).toLowerCase(),
      )
    ),
  )

  const status: RunStatus =
    working && !hasActiveRun
      ? 'starting'
      : normalizeRunStatus(displayedRun?.state)

  const runDisabled =
    working ||
    saving ||
    hasActiveRun ||
    canvasDragging ||
    nodes.length === 0 ||
    !name.trim()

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
    <>
      <header className="relative z-20 flex h-[66px] shrink-0 items-center gap-2 border-b border-[#e5e7eb] bg-white px-3 text-[#171717] dark:border-[#374151] dark:bg-cl-dark-panel dark:text-[#f3f4f6] sm:gap-3 sm:px-5">
        {/* Back */}
        <button
          type="button"
          onClick={onClose}
          title="Back to Timeline"
          aria-label="Back to Timeline"
          className="inline-flex h-9 shrink-0 items-center gap-2 rounded-lg px-2 text-xs font-semibold text-[#626976] hover:bg-[#f3f4f6] dark:text-[#b8bec7] dark:hover:bg-[#1f2937]"
        >
          <ArrowLeft size={17} />
          <span className="hidden lg:inline">Timeline</span>
        </button>

        <span className="hidden h-6 w-px bg-[#e5e7eb] dark:bg-[#374151] sm:block" />

        {/* Undo / Redo */}
        <div
          className="flex shrink-0 items-center gap-1"
          aria-label="Workflow edit history"
        >
          <button
            type="button"
            onClick={undo}
            disabled={!canUndo || working || canvasDragging}
            title="Undo (Ctrl+Z)"
            aria-label="Undo"
            className="grid size-8 place-items-center rounded-lg text-[#52525b] hover:bg-[#f4f4f5] disabled:opacity-30 dark:text-[#b8bec7] dark:hover:bg-[#303744]"
          >
            <Undo2 size={17} />
          </button>

          <button
            type="button"
            onClick={redo}
            disabled={!canRedo || working || canvasDragging}
            title="Redo (Ctrl+Y)"
            aria-label="Redo"
            className="grid size-8 place-items-center rounded-lg text-[#52525b] hover:bg-[#f4f4f5] disabled:opacity-30 dark:text-[#b8bec7] dark:hover:bg-[#303744]"
          >
            <Redo2 size={17} />
          </button>
        </div>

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
            <span className="tabular-nums">
              Run #{displayedRun.id}
              {' · '}
              {displayedRun.progress ?? 0}%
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
          <button
            type="button"
            aria-label={
              liveLoopView
                ? 'Turn off Live Loop view'
                : 'Turn on Live Loop view'
            }
            aria-pressed={liveLoopView}
            title="Show dynamic execution as Ghost Nodes"
            onClick={() => {
              setLiveLoopView(previous => !previous)
              setPage('nodes')
            }}
            className={`inline-flex h-9 shrink-0 items-center gap-1.5 rounded-xl border px-2.5 text-[11px] font-semibold ${
              liveLoopView
                ? 'border-violet-300 bg-violet-50 text-violet-700 dark:border-violet-700 dark:bg-violet-950/40 dark:text-violet-200'
                : 'border-[#e5e7eb] bg-white text-[#626976] hover:bg-[#f6f4fb] dark:border-[#374151] dark:bg-cl-dark-panel dark:text-[#b8bec7]'
            }`}
          >
            {liveLoopView ? <Eye size={16} /> : <EyeOff size={16} />}
            <span className="hidden md:inline">Live loop</span>
            {liveLoopView && status === 'running' && (
              <span className="size-1.5 animate-pulse rounded-full bg-emerald-500" />
            )}
          </button>

          <ThemeToggle compact />

          <button
            type="button"
            className={btn}
            onClick={() => void duplicateDefinition()}
            disabled={working || saving || canvasDragging || !activeId}
            title="Duplicate workflow"
            aria-label="Duplicate workflow"
          >
            <Copy size={16} />
            <span className="hidden 2xl:inline">Duplicate</span>
          </button>

          <button
            type="button"
            className={`${btn} hidden lg:inline-flex`}
            onClick={showToolLibrary}
            title="Find and add a tool"
          >
            <Plus size={16} />
            Add tool
          </button>

          <button
            type="button"
            className={btn}
            onClick={() =>
              setPage(page === 'nodes' ? 'runs' : 'nodes')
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
              {page === 'nodes' ? 'Executions' : 'Editor'}
            </span>
          </button>

          <button
            type="button"
            className={btn}
            onClick={() => void saveWorkflow()}
            disabled={working || saving || !name.trim()}
            title="Save workflow"
          >
            {saving ? (
              <LoaderCircle size={16} className="animate-spin" />
            ) : (
              <Save size={16} />
            )}
            <span className="hidden md:inline">Save</span>
          </button>

          {/* Execution Mode Selector */}
          <button
            type="button"
            onClick={() => setExecuteOpen(true)}
            disabled={runDisabled}
            title={
              hasActiveRun
                ? 'An execution is already running'
                : 'Choose execution mode'
            }
            aria-label={`Workflow: ${RUN_LABELS[status]}`}
            aria-busy={
              status === 'starting' ||
              status === 'queued' ||
              status === 'running' ||
              status === 'cancelling'
            }
            className={`relative inline-flex h-9 min-w-[112px] shrink-0 items-center justify-center gap-2 rounded-xl px-3 text-xs font-semibold shadow-sm transition-all disabled:cursor-not-allowed disabled:opacity-75 ${RUN_STYLES[status]}`}
          >
            <RunStatusIcon status={status} />
            <span className="whitespace-nowrap">
              {RUN_LABELS[status]}
            </span>
            {!hasActiveRun && <ChevronDown size={13} />}
          </button>
        </div>
      </header>

      <WorkflowExecutionLauncher
        studio={studio}
        open={executeOpen}
        onClose={() => setExecuteOpen(false)}
      />
    </>
  )
}

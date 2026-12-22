import { useEffect, useRef, useState } from 'react'

import {
  ArrowLeft,
  CheckCircle2,
  Clock3,
  Copy,
  Eye,
  EyeOff,
  History,
  Home,
  LoaderCircle,
  MessageCircle,
  MoreHorizontal,
  Play,
  Plus,
  Redo2,
  RotateCcw,
  Save,
  Undo2,
  XCircle,
} from 'lucide-react'

import type {
  WorkflowStudioState,
} from '../useWorkflowStudio'

import {
  WorkflowExecutionLauncher,
} from '../runs/WorkflowExecutionLauncher'

import { btn } from '../workflowUI'
import { ThemeToggle } from '../../common/ThemeToggle'

type RunStatus =
  | 'idle'
  | 'starting'
  | 'queued'
  | 'running'
  | 'waiting_input'
  | 'cancelling'
  | 'completed'
  | 'failed'
  | 'cancelled'

const RUN_LABELS: Record<RunStatus, string> = {
  idle: 'Run',
  starting: 'Starting...',
  queued: 'Queued',
  running: 'Running...',
  waiting_input: 'Waiting for input',
  cancelling: 'Cancelling...',
  completed: 'Completed',
  failed: 'Failed',
  cancelled: 'Cancelled',
}

const RUN_STYLES: Record<RunStatus, string> = {
  idle: 'bg-violet-600 text-white',

  starting:
    'border border-blue-600 bg-blue-600 text-white',

  queued:
    'border border-amber-300 bg-amber-100 text-amber-950',

  running:
    'border border-blue-600 bg-blue-600 text-white',

  waiting_input:
    'border border-amber-300 bg-amber-100 text-amber-950',

  cancelling:
    'border border-orange-500 bg-orange-500 text-white',

  completed:
    'border border-emerald-600 bg-emerald-600 text-white',

  failed:
    'border border-red-600 bg-red-600 text-white',

  cancelled:
    'border border-zinc-500 bg-zinc-600 text-white',
}

function normalizeRunStatus(
  value?: string | null,
): RunStatus {
  switch (
    String(value ?? '').toLowerCase()
  ) {
    case 'queued':
    case 'pending':
    case 'waiting':
      return 'queued'

    case 'running':
    case 'in_progress':
      return 'running'

    case 'waiting_input':
      return 'waiting_input'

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
          className="animate-spin"
        />
      )

    case 'queued':
      return <Clock3 size={16} />

    case 'waiting_input':
      return (
        <MessageCircle
          size={16}
          className="animate-pulse"
        />
      )

    case 'completed':
      return <CheckCircle2 size={16} />

    case 'failed':
      return <XCircle size={16} />

    case 'cancelled':
      return <RotateCcw size={16} />

    default:
      return (
        <Play
          size={15}
          fill="currentColor"
        />
      )
  }
}

export function WorkflowTopbar({
  studio,
}: {
  studio: WorkflowStudioState
}) {
  const {
    onClose,
    backTarget,
    name,
    setName,
    run,
    runs,
    activeWorkflowRun,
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
    editHistory,
    moveToEdit,
    duplicateDefinition,
    canvasDragging,
    completedNodes,
    waitingNodes,
  } = studio

  const [saving, setSaving] = useState(false)
  const [editHistoryOpen, setEditHistoryOpen] = useState(false)
  const editHistoryRef = useRef<HTMLDivElement>(null)
  const [optionsOpen, setOptionsOpen] = useState(false)
  const optionsRef = useRef<HTMLDivElement>(null)

  useEffect(() => {
    if (!editHistoryOpen && !optionsOpen) return

    const close = (event: Event) => {
      if (!editHistoryRef.current?.contains(event.target as Node)) {
        setEditHistoryOpen(false)
      }
      if (!optionsRef.current?.contains(event.target as Node)) setOptionsOpen(false)
    }
    const escape = (event: KeyboardEvent) => {
      if (event.key !== 'Escape') return
      const panel = optionsOpen ? optionsRef : editHistoryRef
      panel.current?.querySelector<HTMLButtonElement>('button[aria-controls]')?.focus()
      setEditHistoryOpen(false)
      setOptionsOpen(false)
    }

    document.addEventListener('pointerdown', close)
    document.addEventListener('focusin', close)
    document.addEventListener('keydown', escape)
    return () => {
      document.removeEventListener('pointerdown', close)
      document.removeEventListener('focusin', close)
      document.removeEventListener('keydown', escape)
    }
  }, [editHistoryOpen, optionsOpen])

  const workflowRuns =
    activeId === null
      ? []
      : runs
          .filter(
            item => item.workflow_id === activeId,
          )
          .sort((a, b) => b.id - a.id)

  const selectedWorkflowRun =
    run && run.workflow_id === activeId
      ? run
      : undefined

  const latestWorkflowRun =
    workflowRuns[0]

  const displayedRun =
    activeWorkflowRun ??
    selectedWorkflowRun ??
    latestWorkflowRun

  const hasActiveRun = Boolean(activeWorkflowRun)

  const status: RunStatus =
    working && !hasActiveRun
      ? 'starting'
      : normalizeRunStatus(
          displayedRun?.state,
        )

  const buttonStatus: RunStatus =
    hasActiveRun || working
      ? status
      : 'idle'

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
    <header
      className="
        relative z-20
        flex shrink-0 flex-wrap items-center gap-x-1 gap-y-1.5
        py-2 sm:h-[66px] sm:flex-nowrap sm:py-0
        border-b border-[#e5e7eb]
        bg-white px-2 text-[#171717]
        dark:border-[#374151]
        dark:bg-cl-dark-panel
        dark:text-[#f3f4f6]
        sm:gap-2 lg:gap-3 lg:px-5
      "
    >
      {/* Back / Home navigation */}
      <button
        type="button"
        onClick={onClose}
        title={backTarget?.title ?? 'Go to Home'}
        aria-label={backTarget?.title ?? 'Go to Home'}
        className="
          inline-flex h-9 shrink-0
          items-center gap-2 rounded-lg
          px-2 text-xs font-semibold
          text-[#626976]
          hover:bg-[#f3f4f6]
          dark:text-[#b8bec7]
          dark:hover:bg-[#1f2937]
        "
      >
        {backTarget?.icon === 'back' ? (
          <ArrowLeft size={17} />
        ) : (
          <Home size={17} />
        )}

        <span className="hidden lg:inline">
          {backTarget?.label ?? 'Home'}
        </span>
      </button>

      <span
        className="
          hidden h-6 w-px
          bg-[#e5e7eb]
          dark:bg-[#374151]
          sm:block
        "
      />

      {/* Undo / Redo / History */}
      <div
        ref={editHistoryRef}
        className="
          relative order-2 flex shrink-0 items-center gap-1 sm:order-none
        "
        aria-label="Workflow history controls"
      >
        <button
          type="button"
          onClick={undo}
          disabled={
            !canUndo ||
            working ||
            canvasDragging
          }
          title="Undo (Ctrl+Z)"
          aria-label="Undo"
          className="
            grid size-8 place-items-center
            rounded-lg text-[#52525b]
            hover:bg-[#f4f4f5]
            disabled:opacity-30
            dark:text-[#b8bec7]
            dark:hover:bg-[#303744]
          "
        >
          <Undo2 size={17} />
        </button>

        <button
          type="button"
          onClick={redo}
          disabled={
            !canRedo ||
            working ||
            canvasDragging
          }
          title="Redo (Ctrl+Y)"
          aria-label="Redo"
          className="
            grid size-8 place-items-center
            rounded-lg text-[#52525b]
            hover:bg-[#f4f4f5]
            disabled:opacity-30
            dark:text-[#b8bec7]
            dark:hover:bg-[#303744]
          "
        >
          <Redo2 size={17} />
        </button>

        <button
          type="button"
          onClick={() => setEditHistoryOpen(open => !open)}
          title="Workflow edit history"
          aria-label="Toggle workflow edit history"
          aria-expanded={editHistoryOpen}
          aria-controls="workflow-edit-history"
          className={`
            grid size-8 place-items-center
            rounded-lg transition-colors
            ${
              editHistoryOpen
                ? `
                  bg-violet-100 text-violet-700
                  dark:bg-violet-950/50
                  dark:text-violet-200
                `
                : `
                  text-[#52525b]
                  hover:bg-[#f4f4f5]
                  dark:text-[#b8bec7]
                  dark:hover:bg-[#303744]
                `
            }
          `}
        >
          <History size={17} />
        </button>

        {editHistoryOpen && (
          <div
            id="workflow-edit-history"
            role="dialog"
            aria-label="Workflow edit history"
            className="
              absolute right-0 top-10 z-50 sm:left-0 sm:right-auto
              w-80 max-w-[calc(100vw-16px)] overflow-hidden rounded-xl
              border border-[#e5e7eb]
              bg-white shadow-xl
              dark:border-[#374151]
              dark:bg-cl-dark-panel
            "
          >
            <div className="border-b border-[#e5e7eb] px-3 py-2.5 dark:border-[#374151]">
              <p className="text-xs font-semibold text-[#171717] dark:text-[#f3f4f6]">
                Edit history
              </p>
              <p className="mt-0.5 text-[10px] text-[#71717a] dark:text-[#9ca3af]">
                Select a change to restore that version.
              </p>
            </div>

            <div className="max-h-[min(20rem,calc(100dvh-125px))] overflow-y-auto p-2">
              {editHistory.length === 0 ? (
                <p className="px-2 py-6 text-center text-xs text-[#71717a] dark:text-[#9ca3af]">
                  No changes yet
                </p>
              ) : (
                <ol className="space-y-1">
                  {editHistory.map(entry => (
                    <li
                      key={entry.id}
                    >
                      <button
                        type="button"
                        disabled={entry.current}
                        onClick={() => {
                          setEditHistoryOpen(false)
                          void moveToEdit(entry.version)
                        }}
                        className={`flex w-full gap-2 rounded-lg px-2 py-2 text-left disabled:cursor-default disabled:!opacity-100 ${entry.current ? 'bg-violet-50 dark:bg-violet-950/50' : entry.applied ? 'hover:bg-[#f4f4f5] dark:hover:bg-[#303744]' : 'hover:bg-amber-50 dark:hover:bg-amber-950/20'}`}
                      >
                        <span className={`mt-1.5 size-2 shrink-0 rounded-full ${entry.current ? 'bg-violet-500 ring-2 ring-violet-200 dark:ring-violet-900' : entry.applied ? 'bg-[#d4d4d8] dark:bg-[#52525b]' : 'bg-amber-400'}`} />
                        <span className="min-w-0 flex-1">
                          <span className="block truncate text-xs font-medium text-[#27272a] dark:text-[#e5e7eb]">
                            {entry.action_label}
                          </span>
                          <time
                            dateTime={entry.created_at}
                            className="mt-0.5 block text-[10px] text-[#71717a] dark:text-[#9ca3af]"
                          >
                            {new Date(entry.created_at).toLocaleString([], {
                              month: 'short',
                              day: 'numeric',
                              hour: '2-digit',
                              minute: '2-digit',
                            })}
                            {entry.current ? ' · Current' : entry.applied ? '' : ' · Redo'}
                          </time>
                        </span>
                      </button>
                    </li>
                  ))}
                </ol>
              )}
            </div>
          </div>
        )}
      </div>

      {/* Workflow name */}
      <div
        className="
          order-1 flex min-w-0 flex-1 sm:order-none
          items-center gap-2
          lg:flex-initial
        "
      >
        <input
          aria-label="Workflow name"
          value={name}
          onChange={event =>
            setName(event.target.value)
          }
          placeholder="Untitled Workflow"
          maxLength={160}
          className="
            h-9 w-full min-w-0 truncate focus:text-clip sm:w-auto
            sm:max-w-[200px] focus:border-violet-400
            [field-sizing:content]
            rounded-lg border border-transparent
            bg-transparent px-2
            text-sm font-semibold
            text-[#171717] outline-none
            dark:text-[#f3f4f6]
          "
        />

        <span
          className="
            hidden shrink-0 rounded-md
            bg-[#f4f4f5] px-2 py-1
            text-[10px] font-semibold
            text-[#71717a]
            dark:bg-[#1f2937]
            dark:text-[#b8bec7]
            xl:inline
          "
        >
          {activeId
            ? `#${activeId}`
            : 'Draft'}
        </span>
      </div>

      {/* Execution information */}
      <div
        aria-live="polite"
        className="
          hidden items-center gap-3
          text-[11px] text-[#777]
          dark:text-[#b8bec7]
          2xl:flex
        "
      >
        {displayedRun && (
          <span className="tabular-nums">
            Run #{displayedRun.id}
            {' · '}
            {displayedRun.progress ?? 0}%
          </span>
        )}

        <span
          className="
            inline-flex items-center gap-1
            text-emerald-700
            dark:text-emerald-300
          "
        >
          <CheckCircle2 size={14} />

          {completedNodes}
        </span>

        <span
          className="
            inline-flex items-center gap-1
            text-amber-700
            dark:text-amber-300
          "
        >
          <Clock3 size={14} />

          {waitingNodes}
        </span>
      </div>

      {/* Actions */}
      <div
        className="
          order-3 ml-auto flex w-full shrink-0 items-center justify-between gap-1
          sm:order-none sm:w-auto sm:gap-1.5 lg:gap-2
        "
      >
        <div ref={optionsRef} className="relative lg:contents">
          <button type="button" aria-label="More workflow options" aria-expanded={optionsOpen}
            aria-controls="workflow-options" onClick={() => setOptionsOpen(value => !value)}
            className="grid size-9 place-items-center rounded-lg border border-neutral-200 hover:bg-neutral-50 dark:border-slate-700 dark:hover:bg-slate-800 lg:hidden">
            <MoreHorizontal size={19} />
          </button>
          <div id="workflow-options"
            className={`${optionsOpen ? 'grid' : 'hidden'} absolute left-0 top-11 z-50 w-52 gap-1.5 rounded-2xl border border-neutral-200 bg-white p-2 shadow-xl dark:border-slate-700 dark:bg-cl-dark-panel lg:contents max-lg:[&>div>button]:w-full`}>
            {/* Live Loop */}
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
                setOptionsOpen(false)
                setLiveLoopView(
                  previous => !previous,
                )

                setPage('nodes')
              }}
              className={`
                inline-flex h-9 shrink-0
                items-center justify-center gap-1.5
                rounded-xl border px-2.5
                text-[11px] font-semibold
                transition-colors
                ${
                  liveLoopView
                    ? `
                      border-violet-300
                      bg-violet-50 text-violet-700
                      dark:border-violet-700
                      dark:bg-violet-950/40
                      dark:text-violet-200
                    `
                    : `
                      border-[#e5e7eb]
                      bg-white text-[#626976]
                      hover:bg-[#f6f4fb]
                      dark:border-[#374151]
                      dark:bg-cl-dark-panel
                      dark:text-[#b8bec7]
                    `
                }
              `}
            >
              {liveLoopView ? (
                <Eye size={16} />
              ) : (
                <EyeOff size={16} />
              )}

              <span>
                Live loop
              </span>

              {liveLoopView &&
                status === 'running' && (
                  <span
                    className="
                      size-1.5 animate-pulse
                      rounded-full bg-emerald-500
                    "
                  />
                )}
            </button>

            {/* Duplicate */}
            <button
              type="button"
              className={btn}
              onClick={() => {
                setOptionsOpen(false)
                void duplicateDefinition()
              }}
              disabled={
                working ||
                saving ||
                canvasDragging ||
                !activeId
              }
              title="Duplicate workflow"
              aria-label="Duplicate workflow"
            >
              <Copy size={16} />

              <span className="lg:hidden 2xl:inline">
                Duplicate
              </span>
            </button>
            <ThemeToggle compact showMobileLabel />
          </div>
        </div>

        {/* Add tool */}
        <button
          type="button"
          className={`
            ${btn} max-lg:hidden
          `}
          onClick={showToolLibrary}
          title="Find and add a tool"
        >
          <Plus size={16} />

          Add tool
        </button>

        {/* Execution history */}
        <button
          type="button"
          className={`${btn} max-sm:flex-1 max-sm:gap-1.5 max-sm:px-1`}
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
          aria-pressed={page !== 'nodes'}
        >
          <History size={16} />
          <span className="sm:hidden">{page === 'nodes' ? 'Runs' : 'Editor'}</span>

          <span className="hidden xl:inline">
            {page === 'nodes'
              ? 'Executions'
              : 'Editor'}
          </span>
        </button>

        {/* Save */}
        <button
          type="button"
          className={`${btn} max-sm:flex-1 max-sm:gap-1.5 max-sm:px-1`}
          onClick={() =>
            void saveWorkflow()
          }
          disabled={
            working ||
            saving ||
            !name.trim()
          }
          title="Save workflow"
          aria-label="Save workflow"
        >
          {saving ? (
            <LoaderCircle
              size={16}
              className="animate-spin"
            />
          ) : (
            <Save size={16} />
          )}

          <span className="sm:hidden md:inline">
            Save
          </span>
        </button>

        {/* Compact execution launcher */}
        <WorkflowExecutionLauncher
          studio={studio}
          disabled={runDisabled}
          buttonClass={
            RUN_STYLES[buttonStatus]
          }
          statusIcon={
            <RunStatusIcon
              status={buttonStatus}
            />
          }
          statusLabel={
            RUN_LABELS[buttonStatus]
          }
        />
      </div>
    </header>
  )
}

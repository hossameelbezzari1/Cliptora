import {
  useEffect,
  useRef,
  useState,
  type ReactNode,
} from 'react'

import {
  ChevronDown,
  Play,
  RotateCcw,
  RefreshCw,
  CornerDownRight,
  LoaderCircle,
} from 'lucide-react'

import { api } from '../../lib/api'
import { FormSubmissionDialog } from './FormSubmissionDialog'
import type { WorkflowStudioState } from './useWorkflowStudio'
import type { WorkflowRun } from './workflowTypes'

import {
  WorkflowExecuteDialog,
  type WorkflowExecutionRequest,
  type WorkflowExecutionMode,
} from './WorkflowExecuteDialog'

type Props = {
  studio: WorkflowStudioState
  disabled: boolean
  buttonClass: string
  statusIcon: ReactNode
  statusLabel: string
}

export function WorkflowExecutionLauncher({
  studio,
  disabled,
  buttonClass,
  statusIcon,
  statusLabel,
}: Props) {
  const [submitting, setSubmitting] = useState(false)
  const [menuOpen, setMenuOpen] = useState(false)

  const [formOpen, setFormOpen] = useState(false)

  const formNodes = studio.nodes.filter(
    node => node.type === 'core.form_trigger',
  )

  const formNode = formNodes[0]

  const [dialogMode, setDialogMode] =
    useState<WorkflowExecutionMode | null>(null)

  const menuRef = useRef<HTMLDivElement>(null)
  const triggerRef = useRef<HTMLButtonElement>(null)
  const executionLock = useRef(false)

  const blocked =
    disabled || submitting || studio.working

  useEffect(() => {
    if (!menuOpen) return

    const closeOutside = (event: PointerEvent) => {
      if (
        event.target instanceof Node &&
        !menuRef.current?.contains(event.target)
      ) {
        setMenuOpen(false)
      }
    }

    const closeOnEscape = (event: KeyboardEvent) => {
      if (event.key === 'Escape') {
        setMenuOpen(false)
        triggerRef.current?.focus()
      }
    }

    document.addEventListener(
      'pointerdown',
      closeOutside,
    )

    document.addEventListener(
      'keydown',
      closeOnEscape,
    )

    return () => {
      document.removeEventListener(
        'pointerdown',
        closeOutside,
      )

      document.removeEventListener(
        'keydown',
        closeOnEscape,
      )
    }
  }, [menuOpen])

  useEffect(() => {
    if (blocked) {
      setMenuOpen(false)
    }
  }, [blocked])

  const execute = async (
    request: WorkflowExecutionRequest,
  ): Promise<void> => {
    if (
      executionLock.current ||
      blocked
    ) {
      throw new Error(
        'A workflow operation is already running.',
      )
    }

    executionLock.current = true
    setSubmitting(true)
    setMenuOpen(false)

    try {
      studio.setError(null)

      const definition = await studio.save()

      if (!definition) {
        throw new Error(
          'Unable to save the workflow.',
        )
      }

      if (
        request.execution_mode === 'fresh' &&
        studio.hasVideoSource &&
        studio.sourceId === null
      ) {
        throw new Error(
          'Select a video source before starting a fresh execution.',
        )
      }

      const body = {
        workflow_id: definition.id,
        source_id: studio.sourceId,
        ...request,
      }

      const next = await api<WorkflowRun>(
        `/workflows/${studio.projectId}/runs`,
        {
          method: 'POST',
          body: JSON.stringify(body),
        },
      )

      studio.setRun(next)

      studio.setMessage(
        `Execution #${next.id} queued (${request.execution_mode}).`,
      )

      studio.setPage(
        studio.liveLoopView ? 'nodes' : 'runs',
      )

      try {
        await studio.refreshRuns()
      } catch {
        studio.setError(
          `Execution #${next.id} started, but history could not be refreshed.`,
        )
      }
    } catch (error) {
      const message =
        error instanceof Error
          ? error.message
          : 'Unable to start workflow execution.'

      studio.setError(message)

      throw error
    } finally {
      executionLock.current = false
      setSubmitting(false)
    }
  }

  const runOptions = studio.runs.map(run => ({
    id: run.id,
    state: run.state,
    created_at: run.created_at,
    workflow_id: run.workflow_id,
    source_id: run.source_id,
  }))

  const nodeOptions = studio.nodes.map(node => ({
    id: node.id,
    label: String(
      node.settings.__cliptora_ui_label ??
      studio.catalog.find(
        item => item.type === node.type,
      )?.label ??
      node.type,
    ),
  }))

  const eligibleRuns = runOptions.filter(
    run =>
      run.workflow_id === studio.activeId &&
      run.source_id === studio.sourceId &&
      [
        'completed',
        'failed',
        'cancelled',
      ].includes(run.state),
  )

  const failedRuns = eligibleRuns.filter(
    run =>
      ['failed', 'cancelled'].includes(run.state),
  )

  const options = [
    {
      id: 'fresh',
      label: 'Fresh Execution',
      description: 'Run from the beginning',
      Icon: Play,
      disabled: false,
    },
    {
      id: 'resume',
      label: 'Resume Execution',
      description: 'Continue a previous run',
      Icon: RotateCcw,
      disabled: eligibleRuns.length === 0,
    },
    {
      id: 'retry_failed',
      label: 'Retry Failed',
      description: 'Retry unsuccessful nodes',
      Icon: RefreshCw,
      disabled: failedRuns.length === 0,
    },
    {
      id: 'from_node',
      label: 'Start from Node',
      description: 'Choose a starting node',
      Icon: CornerDownRight,
      disabled: eligibleRuns.length === 0,
    },
  ] as const

  const chooseMode = (
    mode: WorkflowExecutionMode,
  ) => {
    if (blocked) return

    setMenuOpen(false)

    if (mode === 'fresh') {

      if (formNodes.length > 1) {
        studio.setError(
          'Only one Form Trigger is supported per execution.',
        )
        return
      }

      if (formNode) {
        if (formNode.settings.enabled === false) {
          studio.setError('Form Trigger is disabled.')
          return
        }

        if (formNode.depends_on.length > 0) {
          studio.setError(
            'Form Trigger must be a root node.',
          )
          return
        }

        if (formNode.settings.test_mode !== true) {
          setFormOpen(true)
          return
        }
      }

      void execute({
        execution_mode: 'fresh',
      }).catch(() => {
        // Error reported through studio.setError.
      })

      return
    }

    setDialogMode(mode)
  }

  return (
    <>
      <div
        ref={menuRef}
        className="relative shrink-0"
      >
        {/* Split execution button */}
        <div
          className={`
  inline-flex h-9 w-fit shrink-0
  items-center overflow-hidden
  rounded-lg
  transition-colors
  ${buttonClass}
`}
        >
          {/* Direct execution */}
          <button
            type="button"
            disabled={blocked}
            title={
              blocked
                ? statusLabel
                : 'Run workflow from the beginning'
            }
            aria-label="Run workflow"
            aria-busy={submitting || disabled}
            onClick={() => chooseMode('fresh')}
            className="
              inline-flex h-full min-w-[76px]
              items-center justify-center gap-2
              rounded-l-xl px-3
              text-xs font-semibold
              transition-colors duration-150
              hover:bg-black/10
              active:bg-black/15
              disabled:cursor-not-allowed
            "
          >
            {submitting ? (
              <LoaderCircle
                size={15}
                className="animate-spin"
              />
            ) : (
              statusIcon
            )}

            <span className="whitespace-nowrap">
              {submitting
                ? 'Starting...'
                : statusLabel}
            </span>
          </button>

          {/* Separator */}
          <span
            aria-hidden="true"
            className="h-5 w-px bg-white/25"
          />

          {/* Dropdown toggle */}
          <button
            ref={triggerRef}
            type="button"
            disabled={blocked}
            title="Execution options"
            aria-label="Execution options"
            aria-expanded={menuOpen}
            aria-controls="workflow-execution-options"
            onClick={() =>
              setMenuOpen(previous => !previous)
            }
            className="
              grid h-full w-8 place-items-center
              rounded-r-xl
              transition-colors duration-150
              hover:bg-black/10
              active:bg-black/15
              disabled:cursor-not-allowed
            "
          >
            <ChevronDown
              size={14}
              strokeWidth={2}
              className={`
                transition-transform duration-150
                ${menuOpen ? 'rotate-180' : ''}
              `}
            />
          </button>
        </div>

        {/* Compact dropdown */}
        {menuOpen && !blocked && (
          <div
            id="workflow-execution-options"
            aria-label="Execution options"
            className="
              absolute right-0 top-full z-[100]
              mt-2 w-[220px]
              overflow-hidden rounded-xl
              border border-slate-200
              bg-white p-1.5 shadow-xl
              dark:border-slate-700
              dark:bg-cl-dark-panel
            "
          >
            {options.map((option, index) => {
              const Icon = option.Icon

              return (
                <div key={option.id}>
                  {index === 1 && (
                    <div
                      className="
                        my-1 border-t
                        border-slate-100
                        dark:border-slate-700
                      "
                    />
                  )}

                  <button
                    type="button"
                    disabled={option.disabled}
                    title={
                      option.disabled
                        ? 'No eligible previous execution'
                        : option.description
                    }
                    onClick={() =>
                      chooseMode(option.id)
                    }
                    className="
                      flex min-h-9 w-full
                      items-center gap-2.5
                      rounded-lg px-2.5 py-2
                      text-left text-xs font-medium
                      text-slate-700
                      transition-colors duration-150
                      hover:bg-slate-100
                      active:bg-slate-200
                      disabled:cursor-not-allowed
                      disabled:opacity-35
                      dark:text-slate-200
                      dark:hover:bg-slate-700/60
                      dark:active:bg-slate-700
                    "
                  >
                    <Icon
                      size={15}
                      strokeWidth={1.8}
                      className="shrink-0 opacity-75"
                    />

                    <span className="flex-1">
                      {option.label}
                    </span>
                  </button>
                </div>
              )
            })}
          </div>
        )}
      </div>

      {formOpen && formNode && (
        <FormSubmissionDialog
          key={formNode.id}
          settings={formNode.settings}
          working={blocked}
          onClose={() => {
            setFormOpen(false)
            triggerRef.current?.focus()
          }}
          onSubmit={async values => {
            await execute({
              execution_mode: 'fresh',
              form_values: values,
            })
          }}
        />
      )}

      {/* Recovery configuration */}
      {dialogMode !== null && (
        <WorkflowExecuteDialog
          open
          mode={dialogMode}
          working={blocked}
          runs={runOptions}
          nodes={nodeOptions}
          workflowId={studio.activeId}
          sourceId={studio.sourceId}
          onClose={() => {
            setDialogMode(null)
            triggerRef.current?.focus()
          }}
          onExecute={execute}
        />
      )}
    </>
  )
}

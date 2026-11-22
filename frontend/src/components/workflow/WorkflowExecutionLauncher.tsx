
import { useState } from 'react'
import { api } from '../../lib/api'
import type { WorkflowStudioState } from './useWorkflowStudio'
import type { WorkflowRun } from './workflowTypes'
import {
  WorkflowExecuteDialog,
  type WorkflowExecutionRequest,
} from './WorkflowExecuteDialog'

type Props = {
  studio: WorkflowStudioState
  open: boolean
  onClose: () => void
}

export function WorkflowExecutionLauncher({
  studio,
  open,
  onClose,
}: Props) {
  const [submitting, setSubmitting] = useState(false)

  const execute = async (
    request: WorkflowExecutionRequest,
  ): Promise<void> => {
    if (submitting || studio.working) {
      throw new Error('A workflow operation is already running.')
    }

    setSubmitting(true)

    try {
      studio.setError(null)

      // Persist current workflow before starting a new execution.
      // Recovery uses the historical snapshot of the selected run
      // on the backend, not the newly saved definition.
      const definition = await studio.save()

      if (!definition) {
        throw new Error('Unable to save the workflow.')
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

      // Refresh the historical list from MySQL.
      await studio.refreshRuns()

      // Select the newly created execution, not an older run.
      studio.setRun(next)

      studio.setMessage(
        `Execution #${next.id} queued (${request.execution_mode}).`,
      )

      studio.setPage(
        studio.liveLoopView ? 'nodes' : 'runs',
      )
    } catch (error) {
      const message =
        error instanceof Error
          ? error.message
          : 'Unable to start workflow execution.'

      studio.setError(message)
      throw error
    } finally {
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
      studio.catalog.find(item => item.type === node.type)?.label ??
      node.type,
    ),
  }))

  return (
    <WorkflowExecuteDialog
      open={open}
      working={studio.working || submitting}
      runs={runOptions}
      nodes={nodeOptions}
      workflowId={studio.activeId}
      sourceId={studio.sourceId}
      onClose={onClose}
      onExecute={execute}
    />
  )
}

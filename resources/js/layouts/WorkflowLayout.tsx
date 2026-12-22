
import { lazy, Suspense, useState, type ReactNode } from 'react'
import { useNavigate } from 'react-router-dom'
import { useAuth } from '../app/AuthProvider'
import { useAppConfig } from '../lib/appConfig'
import { formDraftPath } from '../components/workflow/editor/form/formDraft'
import { WorkflowTopbar } from '../components/workflow/panels/WorkflowTopbar'
import { ToolLibrary } from '../components/workflow/panels/ToolLibrary'
import {
  WorkflowCanvasSkeleton,
  WorkflowOverlaySkeleton,
  WorkflowRunsSkeleton,
} from '../components/workflow/WorkflowSkeleton'
import type { WorkflowStudioState } from '../components/workflow/useWorkflowStudio'
import { Toast, ToastViewport, type ToastVariant } from '../components/ui/Toast'

const WorkflowCanvas = lazy(() => import('../components/workflow/canvas/WorkflowCanvas').then(module => ({ default: module.WorkflowCanvas })))
const WorkflowRuns = lazy(() => import('../components/workflow/runs/WorkflowRuns').then(module => ({ default: module.WorkflowRuns })))
const WorkflowNodeEditor = lazy(() => import('../components/workflow/panels/WorkflowNodeEditor').then(module => ({ default: module.WorkflowNodeEditor })))
const FormSubmissionDialog = lazy(() => import('../components/workflow/runs/FormSubmissionDialog').then(module => ({ default: module.FormSubmissionDialog })))

type WorkflowLayoutProps = {
  children?: ReactNode
  studio?: WorkflowStudioState
}

export function WorkflowLayout({
  children,
  studio,
}: WorkflowLayoutProps) {
  const navigate = useNavigate()
  const { user } = useAuth()
  const [nodeEditorOpen, setNodeEditorOpen] = useState(false)

  if (!studio) {
    return (
      <main
        className="h-dvh min-h-0 min-w-0 overflow-hidden bg-[#fafafa] dark:bg-[#1f2937] text-[#171717] dark:text-[#f3f4f6]"
        aria-label="Workflow workspace"
      >
        {children}
      </main>
    )
  }

  const {
    error,
    setError,
    message,
    setMessage,
    page,
    libraryOpen,
    selected,
  } = studio

  const app = useAppConfig()
  const draftPath = user && studio.pendingForm
    ? formDraftPath(studio.projectId, studio.activeId, studio.pendingForm.nodeId)
    : undefined
  const messageVariant: ToastVariant = /saved|finished|uploaded|linked|added|copied|pasted|duplicated|restored|arranged|renamed/i.test(message)
    ? 'success'
    : /does not|cannot|more than|no nodes|not available|failed|cancelled/i.test(message)
      ? 'warning'
      : 'info'

  return (
    <main
      className="fixed inset-0 z-[100] flex min-h-0 min-w-0 flex-col overflow-hidden bg-[#fafafa] dark:bg-[#1f2937] text-[#171717] dark:text-[#f3f4f6]"
      aria-label={`${app.name} Workflow Studio`}
    >
      <WorkflowTopbar studio={studio} />

      <ToastViewport>
        {error && <Toast message={error} variant="error" duration={7000} onDismiss={() => setError(null)} />}
        {message && <Toast message={message} variant={messageVariant} duration={message === 'Changes saved automatically.' ? 2600 : 4500} onDismiss={() => setMessage('')} />}
      </ToastViewport>

      <div className="relative flex min-h-0 min-w-0 flex-1 overflow-hidden">
        {libraryOpen && <ToolLibrary studio={studio} onOpenNode={() => setNodeEditorOpen(true)} />}

        <div className="relative flex min-h-0 min-w-0 flex-1 flex-col overflow-hidden">
          <Suspense fallback={page === 'nodes' ? <WorkflowCanvasSkeleton /> : <WorkflowRunsSkeleton />}>
            {page === 'nodes' ? (
              <WorkflowCanvas studio={studio} onOpenNode={() => setNodeEditorOpen(true)} />
            ) : (
              <div className="min-h-0 min-w-0 flex-1 overflow-y-auto [&>section]:h-full [&>section]:w-full">
                <WorkflowRuns studio={studio} />
              </div>
            )}
          </Suspense>
        </div>
      </div>

      <Suspense fallback={<WorkflowOverlaySkeleton />}>
        {studio.pendingForm && (
          <FormSubmissionDialog
            key={`${user?.id}:${draftPath ?? studio.pendingForm.nodeId}`}
            draftPath={draftPath}
            settings={studio.pendingForm.settings}
            projectId={studio.projectId}
            working={studio.working}
            onClose={studio.closeForm}
            onSubmit={studio.submitForm}
          />
        )}
        {nodeEditorOpen && selected && (
          <WorkflowNodeEditor
            studio={studio}
            onExecuteStep={studio.testStep}
            onManageCredentials={() => navigate('/settings')}
            onClose={() => setNodeEditorOpen(false)}
          />
        )}
      </Suspense>
    </main>
  )
}

export default WorkflowLayout

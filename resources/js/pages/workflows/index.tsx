import { useEffect, useMemo, useRef, useState } from 'react'
import { useLocation, useNavigate, useParams, useSearchParams } from 'react-router-dom'

import { WorkflowStudio } from '../../components/workflow/WorkflowStudio'
import { WorkflowStudioSkeleton } from '../../components/workflow/WorkflowSkeleton'
import { resolveWorkflowBackTarget } from '../../components/workflow/workflowNavigation'
import type { WorkflowDefinition } from '../../components/workflow/workflowTypes'
import { api } from '../../lib/api'
import { useAppConfig } from '../../lib/appConfig'
import { useEditor } from '../../stores/editorStore'
import type { Clip, Project, Timeline } from '../../types/index'

const errorMessage = (reason: unknown) => reason instanceof Error ? reason.message : String(reason)

export function WorkflowPage() {
  const { id, workflowId: routeWorkflowId } = useParams()
  const [searchParams] = useSearchParams()
  const location = useLocation()
  const navigate = useNavigate()
  const routeProjectId = id ? Number(id) : null
  const contextProjectId = searchParams.get('project') ? Number(searchParams.get('project')) : null
  const elementId = searchParams.get('element')
  const fromParam = searchParams.get('from')
  const isNew = routeWorkflowId === 'new'
  const workflowId = !isNew && routeWorkflowId ? Number(routeWorkflowId) : null
  const invalidProject = [routeProjectId, contextProjectId].some(value => value !== null && (!Number.isInteger(value) || value < 1))
  const invalidWorkflow = !isNew && (workflowId === null || !Number.isInteger(workflowId) || workflowId < 1)
  const [project, setProject] = useState<Project | null>(null)
  const [projectId, setProjectId] = useState<number | null>(routeProjectId ?? contextProjectId)
  const [element, setElement] = useState<Clip | null>(null)
  const [error, setError] = useState('')
  const [loading, setLoading] = useState(true)
  const linkedWorkflow = useRef<number | null>(workflowId)

  useEffect(() => {
    if (invalidProject || invalidWorkflow || (isNew && routeProjectId === null)) {
      setLoading(false)
      return
    }
    let disposed = false
    setLoading(true)
    setError('')
    void (async () => {
      let effectiveProjectId = routeProjectId ?? contextProjectId
      if (!isNew && effectiveProjectId === null && workflowId !== null) {
        const definition = await api<WorkflowDefinition>(`/workflows/definitions/${workflowId}`)
        effectiveProjectId = definition.project_id ?? definition.project_ids?.[0] ?? null
      }
      if (!effectiveProjectId) throw new Error('Workflow has no execution project.')
      const [projectRow, timeline] = await Promise.all([
        api<Project>(`/projects/${effectiveProjectId}`),
        api<Timeline>(`/projects/${effectiveProjectId}/timeline`),
      ])
      if (disposed) return
      setProjectId(effectiveProjectId)
      useEditor.getState().hydrate(effectiveProjectId, timeline)
      const linkedElement = elementId
        ? timeline.tracks.flatMap(track => track.clips).find(clip => clip.client_id === elementId) ?? null
        : null
      if (isNew) {
        if (!elementId) throw new Error('Create Workflow requires a Timeline Empty Element.')
        if (!linkedElement || (!linkedElement.props?.empty_element && linkedElement.props?.shape_kind !== 'Empty Element')) {
          throw new Error('The linked Empty Element no longer exists.')
        }
      }
      setProject(projectRow)
      setElement(linkedElement)
      if (!isNew && routeProjectId !== null && workflowId !== null) {
        navigate(`/workflows/${workflowId}${elementId ? `?project=${effectiveProjectId}&element=${encodeURIComponent(elementId)}` : ''}`, { replace: true, state: location.state })
      }
    })().catch(reason => {
      if (!disposed) setError(errorMessage(reason))
    }).finally(() => {
      if (!disposed) setLoading(false)
    })
    return () => { disposed = true }
  }, [contextProjectId, elementId, invalidProject, invalidWorkflow, isNew, navigate, routeProjectId, workflowId])

  const initialName = useMemo(() => {
    if (!project) return 'Untitled Workflow'
    return element ? `${project.name} — ${element.name}`.slice(0, 160) : `${project.name} Workflow`.slice(0, 160)
  }, [element, project])

  const initialNodes = useMemo(() => elementId ? [{
    id: 'project',
    type: 'core.project_context',
    depends_on: [],
    when: 'always' as const,
    retry_limit: 1,
    cache: false,
    position: { x: 80, y: 60 },
    settings: { element_id: elementId },
  }] : [], [elementId])

  const linkElement = async (definition: WorkflowDefinition) => {
    if (projectId === null) throw new Error('Workflow has no execution project.')
    if (!elementId || linkedWorkflow.current === definition.id) return
    const state = useEditor.getState()
    const currentElement = state.tracks.flatMap(track => track.clips).find(clip => clip.client_id === elementId)
    if (!currentElement || (!currentElement.props?.empty_element && currentElement.props?.shape_kind !== 'Empty Element')) {
      throw new Error('The linked Empty Element no longer exists.')
    }
    const previousWorkflowId = currentElement.props?.workflow_id ?? null
    state.patchProps(elementId, { workflow_id: definition.id })
    try {
      const current = useEditor.getState()
      const saved = await api<Timeline>(`/projects/${projectId}/timeline`, {
        method: 'PUT',
        body: JSON.stringify({ revision: current.revision, tracks: current.tracks }),
      })
      current.markSaved(saved.revision)
      linkedWorkflow.current = definition.id
      navigate(`/workflows/${definition.id}?project=${projectId}&element=${encodeURIComponent(elementId)}`, { replace: true, state: location.state })
    } catch (reason) {
      useEditor.getState().patchProps(elementId, { workflow_id: previousWorkflowId })
      throw reason
    }
  }

  const backTarget = useMemo(() => resolveWorkflowBackTarget({
    projectId,
    elementId,
    fromParam,
    locationState: location.state,
  }), [elementId, fromParam, location.state, projectId])

  const app = useAppConfig()
  const pageError = invalidProject ? 'Invalid project.' : invalidWorkflow ? 'Invalid workflow.' : error
  if (loading) {
    return <WorkflowStudioSkeleton label={`Loading ${app.name} Workflow Studio`} />
  }
  if (pageError || !project || projectId === null) {
    return <main className="fixed inset-0 z-[100] grid place-items-center bg-[#f7f7f8] dark:bg-[#1f2937] p-6"><section className="max-w-md rounded-2xl border border-red-200 dark:border-red-900/70 bg-white dark:bg-cl-dark-panel p-6 text-center shadow-sm"><h1 className="text-base font-semibold text-[#27272a] dark:text-[#f3f4f6]">Workflow Studio unavailable</h1><p role="alert" className="mt-2 text-sm text-red-700 dark:text-red-300">{pageError || 'Project could not be loaded.'}</p><button type="button" onClick={() => navigate(backTarget.path)} className="mt-5 rounded-lg bg-[#f8fafc] dark:bg-[#27272a] px-4 py-2 text-xs font-semibold text-gray-900 dark:text-white hover:bg-[#f8fafc] dark:hover:bg-[#3f3f46]">{backTarget.title}</button></section></main>
  }

  return (
    <WorkflowStudio
      projectId={projectId}
      initialWorkflowId={workflowId}
      initialName={initialName}
      initialNodes={isNew ? initialNodes : undefined}
      onSaved={linkElement}
      backTarget={backTarget}
      onClose={() => navigate(backTarget.path)}
    />
  )
}

export default WorkflowPage

import { useCallback, useEffect, useMemo, useRef, useState } from 'react'
import { summarizeHome } from '../lib/homeData'
import { api } from '../lib/api'
import type { MediaAsset, Project } from '../types/index'
import type { WorkflowDefinition, WorkflowRun, WorkflowTemplate } from '../components/workflow/workflowTypes'
import type { HomeData, HomeRun, ProjectDraft, WorkflowDraft, WorkflowSummary } from '../types/home'

const emptyData: HomeData = {
  projects: [], workflows: [], executions: [], templates: [],
  stats: { projects: 0, workflows: 0, executions: 0, successRate: 0, successfulExecutions: 0 },
}

const messageOf = (reason: unknown) => reason instanceof Error ? reason.message : String(reason)

export function useHomeData() {
  const [data, setData] = useState<HomeData>(emptyData)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const [loadError, setLoadError] = useState<string | null>(null)
  const [mutating, setMutating] = useState<string | null>(null)

  const pending = useRef<AbortController | null>(null)
  const refresh = useCallback(async () => {
    pending.current?.abort()
    const controller = new AbortController()
    pending.current = controller
    const { signal } = controller
    setLoading(true)
    setError(null)
    try {
      const missing = new Set<string>()
      function optional<T>(request: Promise<T[]>, label: string) {
        return request.catch(() => {
          missing.add(label)
          return []
        })
      }
      const [projects, templates] = await Promise.all([
        api<Project[]>('/projects', { signal }),
        optional(api<WorkflowTemplate[]>('/workflows/templates', { signal }), 'templates'),
      ])
      const rows = await Promise.all(projects.map(async project => {
        // Do not replace missing project links with an editable empty list on network failure.
        const [definitions, runs, media] = await Promise.all([
          api<WorkflowDefinition[]>(`/workflows/${project.id}/definitions`, { signal }),
          optional(api<HomeRun[]>(`/workflows/${project.id}/runs?summary=true`, { signal }), 'recent runs'),
          optional(api<MediaAsset[]>(`/projects/${project.id}/media`, { signal }), 'media'),
        ])
        return { project, definitions, runs, media }
      }))
      if (signal.aborted) return
      setData(summarizeHome(rows, templates))
      setLoadError(missing.size ? `Some data could not be loaded (${[...missing].join(', ')}). Counts may be incomplete.` : null)
    } catch (reason) {
      if (!signal.aborted) setLoadError(`Could not refresh the workspace. ${messageOf(reason)}`)
    } finally {
      if (!signal.aborted) setLoading(false)
    }
  }, [])

  useEffect(() => {
    void refresh()
    return () => pending.current?.abort()
  }, [refresh])

  const perform = useCallback(async <T,>(key: string, task: () => Promise<T>) => {
    setMutating(key)
    setError(null)
    try {
      const result = await task()
      await refresh()
      return result
    } catch (reason) {
      setError(messageOf(reason))
      throw reason
    } finally {
      setMutating(null)
    }
  }, [refresh])

  const actions = useMemo(() => ({
    saveProject(draft: ProjectDraft, id?: number) {
      return perform(`project:${id ?? 'new'}`, () => api<Project>(id ? `/projects/${id}` : '/projects', {
        method: id ? 'PATCH' : 'POST', body: JSON.stringify({ ...draft, workflow_ids: draft.workflowIds, workflowIds: undefined }),
      }))
    },
    duplicateProject(id: number) {
      return perform(`project:${id}`, () => api<Project>(`/projects/${id}/duplicate`, { method: 'POST' }))
    },
    deleteProject(id: number) {
      return perform(`project:${id}`, () => api<void>(`/projects/${id}`, { method: 'DELETE' }))
    },
    saveWorkflow(draft: WorkflowDraft, current?: WorkflowSummary) {
      return perform(`workflow:${current?.id ?? 'new'}`, () => {
        const projectId = current?.projectId ?? draft.projectIds[0]
        return api<WorkflowDefinition>(current
          ? `/workflows/${projectId}/definitions/${current.id}`
          : `/workflows/${projectId}/definitions`, {
            method: current ? 'PUT' : 'POST',
            body: JSON.stringify({ name: draft.name, nodes: draft.nodes, project_ids: draft.projectIds }),
          })
      })
    },
    duplicateWorkflow(workflow: WorkflowSummary) {
      return perform(`workflow:${workflow.id}`, () => api<WorkflowDefinition>(
        `/workflows/${workflow.projectId}/definitions/${workflow.id}/duplicate`, { method: 'POST' },
      ))
    },
    deleteWorkflow(workflow: WorkflowSummary) {
      return perform(`workflow:${workflow.id}`, () => api<void>(
        `/workflows/${workflow.projectId}/definitions/${workflow.id}`, { method: 'DELETE' },
      ))
    },
    runWorkflow(workflow: WorkflowSummary) {
      return perform(`run:${workflow.id}`, () => api<WorkflowRun>(`/workflows/${workflow.projectId}/runs`, {
        method: 'POST', body: JSON.stringify({ workflow_id: workflow.id, source_id: null }),
      }))
    },
  }), [perform])

  return { ...data, loading, error, loadError, mutating, refresh, actions, clearError: () => setError(null) }
}

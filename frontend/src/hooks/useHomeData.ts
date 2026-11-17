import { useCallback, useEffect, useMemo, useState } from 'react'
import { api } from '../lib/api'
import type { MediaAsset, Project } from '../types'
import type { WorkflowDefinition, WorkflowRun, WorkflowTemplate } from '../components/workflow/workflowTypes'
import type { HomeData, ProjectDraft, ProjectSummary, WorkflowDraft, WorkflowSummary } from '../types/home'

const emptyData: HomeData = {
  projects: [], workflows: [], executions: [], templates: [],
  stats: { projects: 0, workflows: 0, executions: 0, successRate: 0, successfulExecutions: 0 },
}

const messageOf = (reason: unknown) => reason instanceof Error ? reason.message : String(reason)

function triggerName(definition: WorkflowDefinition) {
  const type = definition.nodes.find(node => /trigger|source/.test(node.type))?.type ?? 'manual'
  if (type.includes('schedule')) return 'Schedule'
  if (type.includes('telegram')) return 'Telegram'
  if (type.includes('webhook')) return 'Webhook'
  if (type.includes('video_source')) return 'Video source'
  return 'Manual'
}

export function useHomeData() {
  const [data, setData] = useState<HomeData>(emptyData)
  const [loading, setLoading] = useState(true)
  const [error, setError] = useState<string | null>(null)
  const [mutating, setMutating] = useState<string | null>(null)

  const refresh = useCallback(async () => {
    setLoading(true)
    try {
      const [projects, templates] = await Promise.all([
        api<Project[]>('/projects'),
        api<WorkflowTemplate[]>('/workflows/templates').catch(() => []),
      ])
      const rows = await Promise.all(projects.map(async project => {
        const [definitions, runs, media] = await Promise.all([
          api<WorkflowDefinition[]>(`/workflows/${project.id}/definitions`).catch(() => []),
          api<WorkflowRun[]>(`/workflows/${project.id}/runs`).catch(() => []),
          api<MediaAsset[]>(`/projects/${project.id}/media`).catch(() => []),
        ])
        return { project, definitions, runs, media }
      }))

      const projectSummaries: ProjectSummary[] = rows.map(({ project, definitions, media }) => ({
        ...project,
        media,
        mediaCount: media.length,
        workflowCount: definitions.length,
        thumbnail: media.find(item => item.kind === 'image') ?? media.find(item => item.kind === 'video') ?? null,
      }))
      const workflows: WorkflowSummary[] = rows.flatMap(({ project, definitions, runs }) => definitions.map(definition => {
        const workflowRuns = runs.filter(run => run.workflow_id === definition.id)
        return {
          ...definition,
          projectId: project.id,
          projectName: project.name,
          triggerType: triggerName(definition),
          lastRun: workflowRuns[0] ?? null,
          runCount: workflowRuns.length,
        }
      }))
      const names = new Map(workflows.map(item => [`${item.projectId}:${item.id}`, item.name]))
      const executions = rows.flatMap(({ project, runs }) => runs.map(run => ({
        ...run,
        projectId: project.id,
        projectName: project.name,
        workflowName: names.get(`${project.id}:${run.workflow_id}`) ?? `Workflow #${run.workflow_id}`,
      }))).sort((a, b) => Date.parse(b.created_at) - Date.parse(a.created_at))
      const successful = executions.filter(item => item.state === 'completed').length
      setData({
        projects: projectSummaries,
        workflows: workflows.sort((a, b) => Date.parse(b.updated_at ?? '') - Date.parse(a.updated_at ?? '')),
        executions,
        templates,
        stats: {
          projects: projects.length,
          workflows: workflows.length,
          executions: executions.length,
          successfulExecutions: successful,
          successRate: executions.length ? Math.round((successful / executions.length) * 100) : 0,
        },
      })
      setError(null)
    } catch (reason) {
      setError(messageOf(reason))
    } finally {
      setLoading(false)
    }
  }, [])

  useEffect(() => { void refresh() }, [refresh])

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
        method: id ? 'PATCH' : 'POST', body: JSON.stringify(draft),
      }))
    },
    duplicateProject(id: number) {
      return perform(`project:${id}`, () => api<Project>(`/projects/${id}/duplicate`, { method: 'POST' }))
    },
    deleteProject(id: number) {
      return perform(`project:${id}`, () => api<void>(`/projects/${id}`, { method: 'DELETE' }))
    },
    async saveWorkflow(draft: WorkflowDraft, current?: WorkflowSummary) {
      return perform(`workflow:${current?.id ?? 'new'}`, async () => {
        const targetIds = draft.projectIds.length ? draft.projectIds : [current?.projectId].filter(Boolean) as number[]
        const saved: WorkflowDefinition[] = []
        for (const projectId of targetIds) {
          const editingOriginal = current && projectId === current.projectId
          saved.push(await api<WorkflowDefinition>(editingOriginal
            ? `/workflows/${projectId}/definitions/${current.id}`
            : `/workflows/${projectId}/definitions`, {
              method: editingOriginal ? 'PUT' : 'POST',
              body: JSON.stringify({ name: draft.name, nodes: draft.nodes }),
            }))
        }
        return saved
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

  return { ...data, loading, error, mutating, refresh, actions }
}

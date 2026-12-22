import type { MediaAsset, Project } from '../types/index'
import type { HomeData, HomeRun, WorkflowSummary } from '../types/home'
import type { WorkflowDefinition, WorkflowTemplate } from '../components/workflow/workflowTypes'

type ProjectRow = {
  project: Project
  definitions: WorkflowDefinition[]
  runs: HomeRun[]
  media: MediaAsset[]
}

function triggerName(definition: WorkflowDefinition) {
  const type = definition.nodes.find(node => /trigger|source/.test(node.type))?.type ?? 'manual'
  if (type.includes('schedule')) return 'Schedule'
  if (type.includes('telegram')) return 'Telegram'
  if (type.includes('webhook')) return 'Webhook'
  if (type.includes('video_source')) return 'Video source'
  if (type.includes('form')) return 'Form'
  return 'Manual'
}

const timestamp = (date?: string) => Date.parse(date ?? '') || 0

export function summarizeHome(rows: ProjectRow[], templates: WorkflowTemplate[]): HomeData {
  const projects = rows.map(({ project, definitions, media }) => ({
    ...project,
    media,
    mediaCount: media.length,
    workflowCount: definitions.length,
    thumbnail: media.find(item => item.kind === 'image') ?? media.find(item => item.kind === 'video') ?? null,
  }))

  // A shared workflow has one definition, but its runs belong to individual projects.
  const names = new Map(projects.map(project => [project.id, project.name]))
  const definitions = new Map<number, WorkflowDefinition>()
  const links = new Map<number, Set<number>>()
  for (const { project, definitions: list } of rows) {
    for (const definition of list) {
      definitions.set(definition.id, definition)
      const ids = links.get(definition.id) ?? new Set(definition.project_ids)
      ids.add(project.id)
      links.set(definition.id, ids)
    }
  }

  const executions = rows.flatMap(({ project, runs }) => runs.map(run => ({
    ...run,
    projectId: project.id,
    projectName: project.name,
    workflowName: definitions.get(run.workflow_id)?.name ?? `Workflow #${run.workflow_id}`,
  }))).sort((a, b) => timestamp(b.created_at) - timestamp(a.created_at) || b.id - a.id)

  const counts = new Map<number, number>()
  const latest = new Map<number, HomeRun>()
  let successfulExecutions = 0
  for (const run of executions) {
    if (!latest.has(run.workflow_id)) latest.set(run.workflow_id, run)
    counts.set(run.workflow_id, (counts.get(run.workflow_id) ?? 0) + 1)
    if (run.state === 'completed') successfulExecutions++
  }

  const workflows: WorkflowSummary[] = Array.from(definitions.values(), definition => {
    const projectIds = Array.from(links.get(definition.id) ?? [])
    const projectNames = projectIds.map(id => names.get(id)).filter((name): name is string => Boolean(name))
    const primary = definition.project_id
    return {
      ...definition,
      projectId: primary !== undefined && projectIds.includes(primary) ? primary : projectIds[0],
      projectIds,
      projectNames,
      projectName: projectNames.join(', '),
      triggerType: triggerName(definition),
      lastRun: latest.get(definition.id) ?? null,
      runCount: counts.get(definition.id) ?? 0,
    }
  })
  workflows.sort((a, b) => timestamp(b.updated_at) - timestamp(a.updated_at))

  return {
    projects, workflows, executions, templates,
    stats: {
      projects: projects.length,
      workflows: workflows.length,
      executions: executions.length,
      successfulExecutions,
      successRate: executions.length ? Math.round((successfulExecutions / executions.length) * 100) : 0,
    },
  }
}

export function matchesWorkflow(workflow: WorkflowSummary, query: string) {
  return [workflow.name, workflow.projectName, workflow.triggerType, workflow.lastRun?.state.replaceAll('_', ' ') ?? 'ready']
    .join(' ').toLowerCase().includes(query.trim().toLowerCase())
}

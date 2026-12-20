import type { MediaAsset, Project } from './index'
import type { WorkflowDefinition, WorkflowNode, WorkflowRun, WorkflowTemplate } from '../components/workflow/workflowTypes'

export type HomeTab = 'dashboard' | 'projects' | 'workflows'
export type SortDirection = 'recent' | 'oldest' | 'name'
export type HomeRun = Pick<WorkflowRun, 'id' | 'workflow_id' | 'state' | 'created_at'>

export type ProjectSummary = Project & {
  media: MediaAsset[]
  mediaCount: number
  workflowCount: number
  thumbnail: MediaAsset | null
}

export type WorkflowSummary = WorkflowDefinition & {
  projectId: number
  projectIds: number[]
  projectNames: string[]
  projectName: string
  triggerType: string
  lastRun: HomeRun | null
  runCount: number
}

export type ExecutionSummary = HomeRun & {
  projectId: number
  projectName: string
  workflowName: string
}

export type HomeStats = {
  projects: number
  workflows: number
  executions: number
  successRate: number
  successfulExecutions: number
}

export type HomeData = {
  projects: ProjectSummary[]
  workflows: WorkflowSummary[]
  executions: ExecutionSummary[]
  templates: WorkflowTemplate[]
  stats: HomeStats
}

export type ProjectDraft = Pick<Project, 'name' | 'width' | 'height' | 'fps'> & { workflowIds?: number[] }

export type WorkflowDraft = {
  name: string
  projectIds: number[]
  nodes: WorkflowNode[]
}

export type Notice = {
  id: number
  message: string
  variant: 'success' | 'error' | 'info'
}

import test from 'node:test'
import assert from 'node:assert/strict'
import { matchesWorkflow, summarizeHome } from '../../resources/js/lib/homeData.ts'

const project = (id: number, name: string) => ({
  id, name, width: 1920, height: 1080, fps: 30, revision: 1,
  created_at: '2026-01-01', updated_at: '2026-01-01',
})
const shared = { id: 5, project_id: 2, project_ids: [1, 2], name: 'Cut', nodes: [] }
const result = summarizeHome([
  { project: project(1, 'Paris'), definitions: [shared], media: [], runs: [
    { id: 11, workflow_id: 5, state: 'completed', created_at: '2026-01-01' },
  ] },
  { project: project(2, 'Madrid'), definitions: [shared], media: [], runs: [
    { id: 12, workflow_id: 5, state: 'waiting_input', created_at: '2026-01-02' },
    { id: 10, workflow_id: 7, state: 'failed', created_at: '2025-12-31' },
  ] },
], [])

test('shared workflows retain the primary project and display names across projects', () => {
  assert.equal(result.workflows.length, 1)
  assert.equal(result.workflows[0].projectId, 2)
  assert.equal(result.workflows[0].projectName, 'Paris, Madrid')
  assert.deepEqual(result.executions.map(run => run.workflowName), ['Cut', 'Cut', 'Workflow #7'])
  assert.equal(result.workflows[0].runCount, 2)
  assert.equal(result.workflows[0].lastRun?.id, 12)
  assert.deepEqual(result.stats, { projects: 2, workflows: 1, executions: 3, successfulExecutions: 1, successRate: 33 })
})

test('workflow search handles project names, whitespace and waiting status', () => {
  assert.equal(matchesWorkflow(result.workflows[0], '  MADRID '), true)
  assert.equal(matchesWorkflow(result.workflows[0], 'waiting input'), true)
  assert.equal(matchesWorkflow(result.workflows[0], 'failed'), false)
})

test('empty workspace and legacy definitions without explicit project links', () => {
  assert.equal(summarizeHome([], []).stats.successRate, 0)
  const legacy = summarizeHome([1, 2].map(id => ({
    project: project(id, 'Project ' + id), definitions: [{ id: 1, name: 'Older', nodes: [] }], media: [], runs: [],
  })), [])
  assert.deepEqual(legacy.workflows[0].projectIds, [1, 2])
  assert.equal(legacy.workflows[0].lastRun, null)
  assert.equal(matchesWorkflow(legacy.workflows[0], 'ready'), true)
})

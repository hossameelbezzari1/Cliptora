import test from 'node:test'
import assert from 'node:assert/strict'
import { liveWorkflowRun, selectRunHistory } from '../../resources/js/components/workflow/runs/runHistory.ts'

const active = { id: 3, workflow_id: 8, state: 'waiting_input' }
const failed = { id: 2, workflow_id: 8, state: 'error' }
const other = { id: 1, workflow_id: 4, state: 'completed' }
const runs = [active, failed, other]

test('only an active execution in this workflow blocks another launch', () => {
  assert.equal(liveWorkflowRun(runs, 8, failed), active)
  assert.equal(liveWorkflowRun(runs, 4, active), null)
  assert.equal(liveWorkflowRun(runs, 8, { ...active, state: 'completed' }), null)
  assert.equal(liveWorkflowRun([], 8, active), active)
})

test('execution previews stay inside the current workflow and filter', () => {
  assert.equal(selectRunHistory(runs, 8, active, failed.id, 'all').preview, failed)
  assert.equal(selectRunHistory(runs, 8, active, failed.id, 'waiting_input').preview, active)
  assert.equal(selectRunHistory(runs, 8, active, active.id, 'failed').preview, failed)
  assert.equal(selectRunHistory(runs, 4, active, failed.id, 'all').preview, other)
})

test('a filter with no results clears stale execution actions', () => {
  assert.deepEqual(selectRunHistory(runs, 8, active, failed.id, 'completed'), {
    hasRuns: true, visibleRuns: [], preview: null,
  })
  assert.equal(selectRunHistory(runs, null, active, null, 'all').hasRuns, false)
})

test('a new run appears once while the history request catches up', () => {
  const fresh = { ...active, id: 4, state: 'queued' }
  const before = selectRunHistory(runs, 8, fresh, null, 'running')
  const after = selectRunHistory([fresh, ...runs], 8, fresh, null, 'running')
  assert.deepEqual(before.visibleRuns, [fresh])
  assert.deepEqual(before, after)
  assert.equal(runs.length, 3)
})

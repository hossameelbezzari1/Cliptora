import test from 'node:test'
import assert from 'node:assert/strict'
import { hasRoute, route, routeIs, ROUTE_MANIFEST } from '../../resources/js/lib/route.ts'

test('route() generates typed URLs for web and API routes from backend manifest', () => {
  assert.equal(hasRoute('dashboard'), true)
  assert.equal(hasRoute('projects.editor'), true)
  assert.equal(hasRoute('api.projects.listing'), true)
  assert.equal(hasRoute('nonexistent.route'), false)

  assert.equal(route('dashboard'), '/dashboard')
  assert.equal(route('dashboard', { tab: 'workflows' }), '/dashboard?tab=workflows')
  assert.equal(route('projects.editor', { id: 15 }), '/projects/15/editor')
  assert.equal(
    route('projects.workflows.show', { id: 15, workflowId: 'wf-9', element: 'clip 1' }),
    '/projects/15/workflows/wf-9?element=clip+1',
  )
  assert.equal(route('api.projects.get', { project_id: 42 }), '/api/v1/projects/42')
})

test('route() throws on missing required parameters', () => {
  assert.throws(
    () => route('projects.editor', {} as never),
    /Missing required parameter\(s\) \[id\]/,
  )
})

test('routeIs() matches wildcard route name patterns', () => {
  assert.equal(routeIs('projects.*', 'projects.editor'), true)
  assert.equal(routeIs('projects.*', 'dashboard'), false)
  assert.equal(routeIs('dashboard', 'dashboard'), true)
  assert.equal(routeIs('dashboard', null), false)
})

test('generated route manifest exposes parameters and methods from Python registry', () => {
  const editor = ROUTE_MANIFEST['projects.editor']
  assert.ok(editor)
  assert.deepEqual(editor.methods, ['GET'])
  assert.deepEqual(editor.parameters, ['id'])
})

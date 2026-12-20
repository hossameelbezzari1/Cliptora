import test from 'node:test'
import assert from 'node:assert/strict'
import {
  matchesSchemaCondition,
  readSchemaValue,
  reconcileSchemaRecord,
  resolveDynamicSchema,
} from '../../resources/js/components/workflow/editor/workflowSchemaEngine.ts'
import {
  registeredWorkflowWidgets,
  resolveWorkflowWidget,
} from '../../resources/js/components/workflow/editor/workflowWidgetRegistry.ts'

test('unified widget registry resolves aliases, explicit widgets and inferred types', () => {
  assert.equal(resolveWorkflowWidget({ widget: 'collection' }), 'array')
  assert.equal(resolveWorkflowWidget({ widget: 'textarea' }), 'textarea')
  assert.equal(resolveWorkflowWidget({ enum: ['a', 'b'] }), 'select')
  assert.equal(resolveWorkflowWidget({ type: 'boolean' }), 'boolean')
  assert.equal(resolveWorkflowWidget(undefined, { nested: true }), 'object')
  assert.ok(registeredWorkflowWidgets().includes('upstream'))
})

test('dependency conditions support nested paths, groups and operators', () => {
  const scope = {
    provider: 'openai',
    config: { retries: 3, tags: ['video', 'public'] },
  }

  assert.equal(readSchemaValue(scope, 'config.retries'), 3)
  assert.equal(matchesSchemaCondition({ provider: ['openai', 'gemini'] }, scope), true)
  assert.equal(matchesSchemaCondition({ 'config.retries': { $gte: 2 } }, scope), true)
  assert.equal(matchesSchemaCondition({ 'config.tags': { $contains: 'video' } }, scope), true)
  assert.equal(matchesSchemaCondition({
    all: [
      { provider: 'openai' },
      { any: [{ 'config.retries': { $gt: 5 } }, { 'config.retries': 3 }] },
    ],
  }, scope), true)
})

test('dynamic schemas change field type and derived values are reconciled', () => {
  type Schema = {
    type?: string
    default?: unknown
    value_from?: string
    dynamic_schema?: {
      depends_on?: string
      cases?: Record<string, Partial<Schema>>
    }
  }

  const schemas: Record<string, Schema> = {
    type: { type: 'string', default: 'number' },
    source: { type: 'string', default: '42' },
    value: {
      type: 'string',
      dynamic_schema: {
        depends_on: 'type',
        cases: { number: { type: 'number' }, checkbox: { type: 'boolean' } },
      },
    },
    mirror: { type: 'number', value_from: 'source' },
  }

  const resolved = resolveDynamicSchema(schemas.value, { type: 'number' })
  assert.equal(resolved?.type, 'number')

  const values = reconcileSchemaRecord(schemas, {
    type: 'number',
    source: '42',
    value: '12.5',
  })

  assert.equal(values.value, 12.5)
  assert.equal(values.mirror, 42)
})

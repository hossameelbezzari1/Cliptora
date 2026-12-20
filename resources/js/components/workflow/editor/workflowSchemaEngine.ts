export type DependencyOperator = {
  $contains?: unknown
  $eq?: unknown
  $exists?: boolean
  $gt?: number
  $gte?: number
  $in?: unknown[]
  $lt?: number
  $lte?: number
  $ne?: unknown
  $nin?: unknown[]
  $truthy?: boolean
}

export type DependencyCondition =
  | Record<string, unknown>
  | { all: DependencyCondition[] }
  | { any: DependencyCondition[] }
  | { not: DependencyCondition }

export type DynamicSchemaRule<T> = {
  when: DependencyCondition
  schema: Partial<T>
}

export type DynamicSchemaDefinition<T> = {
  depends_on?: string
  cases?: Record<string, Partial<T>>
  default?: Partial<T>
  rules?: Array<DynamicSchemaRule<T>>
}

export type DerivedValueDefinition =
  | string
  | {
      path: string
      fallback?: unknown
      cases?: Record<string, unknown>
    }

export type DynamicSchemaLike<T> = {
  type?: string
  default?: unknown
  enum?: unknown[]
  properties?: Record<string, T>
  items?: T
  visible_if?: DependencyCondition
  disabled_if?: DependencyCondition
  clear_when_hidden?: boolean
  value_from?: DerivedValueDefinition
  dynamic_schema?: DynamicSchemaDefinition<T>
}

const blockedSegments = new Set([
  '__proto__',
  'constructor',
  'prototype',
])

function isRecord(value: unknown): value is Record<string, unknown> {
  return value !== null && typeof value === 'object' && !Array.isArray(value)
}

function sameValue(left: unknown, right: unknown): boolean {
  if (Object.is(left, right)) return true

  if (
    (typeof left === 'string' || typeof left === 'number' || typeof left === 'boolean') &&
    (typeof right === 'string' || typeof right === 'number' || typeof right === 'boolean')
  ) {
    return String(left) === String(right)
  }

  return false
}

export function readSchemaValue(
  scope: Record<string, unknown>,
  path: string,
): unknown {
  const normalized = path
    .trim()
    .replace(/^\$\.?/, '')
    .replace(/\[(\d+)]/g, '.$1')

  if (!normalized) return scope

  let current: unknown = scope

  for (const segment of normalized.split('.').filter(Boolean)) {
    if (blockedSegments.has(segment) || !isRecord(current) && !Array.isArray(current)) {
      return undefined
    }

    current = (current as Record<string, unknown>)[segment]
  }

  return current
}

function matchesOperator(actual: unknown, operator: DependencyOperator): boolean {
  if ('$exists' in operator && operator.$exists !== (actual !== undefined)) return false
  if ('$eq' in operator && !sameValue(actual, operator.$eq)) return false
  if ('$ne' in operator && sameValue(actual, operator.$ne)) return false
  if ('$in' in operator && !operator.$in?.some(item => sameValue(actual, item))) return false
  if ('$nin' in operator && operator.$nin?.some(item => sameValue(actual, item))) return false
  if ('$truthy' in operator && Boolean(actual) !== operator.$truthy) return false

  if ('$contains' in operator) {
    const contains = Array.isArray(actual)
      ? actual.some(item => sameValue(item, operator.$contains))
      : typeof actual === 'string' && actual.includes(String(operator.$contains ?? ''))

    if (!contains) return false
  }

  const numeric = typeof actual === 'number' ? actual : Number(actual)
  if ('$gt' in operator && !(Number.isFinite(numeric) && numeric > Number(operator.$gt))) return false
  if ('$gte' in operator && !(Number.isFinite(numeric) && numeric >= Number(operator.$gte))) return false
  if ('$lt' in operator && !(Number.isFinite(numeric) && numeric < Number(operator.$lt))) return false
  if ('$lte' in operator && !(Number.isFinite(numeric) && numeric <= Number(operator.$lte))) return false

  return true
}

function matchesExpected(actual: unknown, expected: unknown): boolean {
  if (Array.isArray(expected)) {
    return expected.some(item => sameValue(actual, item))
  }

  if (isRecord(expected) && Object.keys(expected).some(key => key.startsWith('$'))) {
    return matchesOperator(actual, expected as DependencyOperator)
  }

  return sameValue(actual, expected)
}

export function matchesSchemaCondition(
  condition: DependencyCondition | undefined,
  scope: Record<string, unknown>,
): boolean {
  if (!condition) return true

  if ('all' in condition && Array.isArray(condition.all)) {
    return condition.all.every(item => matchesSchemaCondition(item, scope))
  }

  if ('any' in condition && Array.isArray(condition.any)) {
    return condition.any.some(item => matchesSchemaCondition(item, scope))
  }

  if ('not' in condition && isRecord(condition.not)) {
    return !matchesSchemaCondition(condition.not as DependencyCondition, scope)
  }

  return Object.entries(condition).every(([path, expected]) =>
    matchesExpected(readSchemaValue(scope, path), expected),
  )
}

function mergeSchema<T>(base: T, patch: Partial<T> | undefined): T {
  if (!patch) return base

  const next = { ...base, ...patch }
  const baseRecord = base as Record<string, unknown>
  const patchRecord = patch as Record<string, unknown>

  if (isRecord(baseRecord.properties) && isRecord(patchRecord.properties)) {
    ;(next as Record<string, unknown>).properties = {
      ...baseRecord.properties,
      ...patchRecord.properties,
    }
  }

  return next
}

export function resolveDynamicSchema<
  T extends DynamicSchemaLike<T>,
>(schema: T | undefined, scope: Record<string, unknown>): T | undefined {
  if (!schema) return undefined

  let resolved = { ...schema } as T
  const dynamic = schema.dynamic_schema

  if (!dynamic) return resolved

  if (dynamic.depends_on && dynamic.cases) {
    const selector = readSchemaValue(scope, dynamic.depends_on)
    const selected = dynamic.cases[String(selector ?? '')] ?? dynamic.default
    resolved = mergeSchema(resolved, selected)
  }

  for (const rule of dynamic.rules ?? []) {
    if (matchesSchemaCondition(rule.when, scope)) {
      resolved = mergeSchema(resolved, rule.schema)
    }
  }

  return resolved
}

export function resolveDerivedSchemaValue(
  definition: DerivedValueDefinition,
  scope: Record<string, unknown>,
): unknown {
  if (typeof definition === 'string') {
    return readSchemaValue(scope, definition)
  }

  const source = readSchemaValue(scope, definition.path)
  const mapped = definition.cases?.[String(source ?? '')]

  if (mapped !== undefined) return mapped
  return source === undefined ? definition.fallback : source
}

export function coerceSchemaValue(value: unknown, type: string | undefined): unknown {
  if (value === undefined || value === null) return value

  if (type === 'string') return typeof value === 'string' ? value : String(value)

  if (type === 'number' || type === 'integer') {
    if (value === '') return null
    const numeric = typeof value === 'number' ? value : Number(value)
    if (!Number.isFinite(numeric)) return null
    return type === 'integer' ? Math.trunc(numeric) : numeric
  }

  if (type === 'boolean') {
    if (typeof value === 'boolean') return value
    if (value === 'false' || value === '0' || value === 0) return false
    return Boolean(value)
  }

  if (type === 'array') return Array.isArray(value) ? value : []
  if (type === 'object') return isRecord(value) ? value : {}

  return value
}

export function reconcileSchemaRecord<
  T extends DynamicSchemaLike<T>,
>(
  schemas: Record<string, T>,
  values: Record<string, unknown>,
): Record<string, unknown> {
  let next = { ...values }

  for (const [name, original] of Object.entries(schemas)) {
    const scope = {
      ...Object.fromEntries(
        Object.entries(schemas).map(([key, field]) => [key, field.default]),
      ),
      ...next,
    }
    const schema = resolveDynamicSchema(original, scope) as T
    const visible = matchesSchemaCondition(schema.visible_if, scope)

    if (!visible && schema.clear_when_hidden) {
      delete next[name]
      continue
    }

    if (schema.value_from !== undefined) {
      next[name] = coerceSchemaValue(
        resolveDerivedSchemaValue(schema.value_from, scope),
        schema.type,
      )
      continue
    }

    if (next[name] === undefined && schema.default !== undefined) {
      next[name] = structuredClone(schema.default)
    } else if (original.dynamic_schema && next[name] !== undefined) {
      next[name] = coerceSchemaValue(next[name], schema.type)
    }
  }

  return next
}

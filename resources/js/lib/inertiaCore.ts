/**
 * Pure TypeScript helpers for CLIPTORA's Laravel-style Inertia runtime.
 * Kept framework-free so it can be unit tested directly with `node --test`.
 */

export type InertiaPage<TProps extends Record<string, unknown> = Record<string, unknown>> = {
  component: string
  props: TProps
  url: string
  version: string
  route?: string | null
  params?: Record<string, string>
}

export type VisitOptions = {
  replace?: boolean
  preserveScroll?: boolean
  only?: string[]
}

const VALID_COMPONENT = /^[A-Za-z0-9_-]+(?:\/[A-Za-z0-9_-]+)*$/

export function normalizeComponentName(component: string): string {
  const clean = String(component || '').trim().replace(/^\/+|\/+$/g, '')
  if (!VALID_COMPONENT.test(clean)) {
    throw new Error(`Invalid Inertia page component: ${component}`)
  }
  return clean
}

export function resolvePageModuleKey(component: string, availableKeys: readonly string[]): string | null {
  const clean = normalizeComponentName(component)
  const candidates = [
    `../pages/${clean}.tsx`,
    `../pages/${clean}/index.tsx`,
    `./pages/${clean}.tsx`,
    `./pages/${clean}/index.tsx`,
  ]

  for (const exact of candidates) {
    if (availableKeys.includes(exact)) {
      return exact
    }
  }

  const lowerTargets = new Set(candidates.map(item => item.toLowerCase()))
  for (const key of availableKeys) {
    if (lowerTargets.has(key.toLowerCase())) {
      return key
    }
  }

  return null
}

export function extractPageComponent<TComponent = unknown>(
  moduleExports: Record<string, unknown>,
  componentName: string,
): TComponent | null {
  if (typeof moduleExports.default === 'function') {
    return moduleExports.default as TComponent
  }

  const leaf = componentName.split('/').pop() || componentName
  if (typeof moduleExports[leaf] === 'function') {
    return moduleExports[leaf] as TComponent
  }

  const lowerLeaf = leaf.toLowerCase()
  for (const [exportName, value] of Object.entries(moduleExports)) {
    if (typeof value === 'function' && exportName.toLowerCase() === lowerLeaf) {
      return value as TComponent
    }
  }

  // Fallback for index.tsx modules exporting a single PascalCase page component (e.g. WorkflowPage).
  const fnExports = Object.entries(moduleExports).filter(
    ([name, value]) => typeof value === 'function' && /^[A-Z]/.test(name),
  )
  if (fnExports.length === 1) {
    return fnExports[0][1] as TComponent
  }
  const pageExport = fnExports.find(([name]) => name.endsWith('Page'))
  if (pageExport) {
    return pageExport[1] as TComponent
  }

  return null
}

export function mergeInertiaProps<TProps extends Record<string, unknown>>(
  current: TProps,
  incoming: Record<string, unknown>,
  only?: string[],
): TProps {
  if (only && only.length > 0) {
    return {
      ...current,
      ...incoming,
    } as TProps
  }
  return incoming as TProps
}

export function sanitizeInternalUrl(url: string): string {
  const value = String(url || '').trim()
  if (!value) return '/'
  if (value.startsWith('/') && !value.startsWith('//')) {
    return value
  }
  try {
    const parsed = new URL(value)
    return `${parsed.pathname}${parsed.search}${parsed.hash}` || '/'
  } catch {
    return '/'
  }
}

export function isInertiaPagePayload(value: unknown): value is InertiaPage {
  if (!value || typeof value !== 'object') return false
  const record = value as Record<string, unknown>
  return (
    typeof record.component === 'string' &&
    record.component.length > 0 &&
    typeof record.url === 'string' &&
    typeof record.version === 'string' &&
    record.props !== null &&
    typeof record.props === 'object'
  )
}

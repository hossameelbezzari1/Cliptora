/**
 * Ziggy-inspired typed route URL generator for React + TypeScript.
 *
 * Uses `ROUTE_MANIFEST` auto-generated from Python's Route registry via:
 *     python -m app.console route:export
 *
 * Example:
 *     route('projects.editor', { id: 15 })       // "/projects/15/editor"
 *     route('dashboard', { tab: 'workflows' })   // "/dashboard?tab=workflows"
 */

import {
  ROUTE_MANIFEST,
  type RouteManifestEntry,
  type RouteName,
  type RouteParamMap,
} from './routes.generated.ts'

export { ROUTE_MANIFEST } from './routes.generated.ts'
export type { RouteManifestEntry, RouteName, RouteParamMap } from './routes.generated.ts'

const PARAM_TOKEN = /\{([A-Za-z_][A-Za-z0-9_]*)(?::[^}]+)?\}/g

export function hasRoute(name: string): name is RouteName {
  return Object.prototype.hasOwnProperty.call(ROUTE_MANIFEST, name)
}

export function route<TName extends RouteName>(
  name: TName,
  params?: RouteParamMap<TName> | Record<string, string | number | boolean | null | undefined>,
  absolute = false,
): string {
  const entry: RouteManifestEntry | undefined = ROUTE_MANIFEST[name]
  if (!entry) {
    throw new Error(`Route [${String(name)}] is not defined in the backend manifest.`)
  }

  const remaining: Record<string, unknown> = { ...(params ?? {}) }
  const defaults = entry.defaults ?? {}
  const missing: string[] = []

  const substituteParam = (_match: string, paramName: string): string => {
    if (remaining[paramName] !== undefined && remaining[paramName] !== null) {
      const value = remaining[paramName]
      delete remaining[paramName]
      return encodeURIComponent(String(value))
    }
    if (defaults[paramName] !== undefined && defaults[paramName] !== null) {
      return encodeURIComponent(String(defaults[paramName]))
    }
    missing.push(paramName)
    return _match
  }

  const path = entry.uri.replace(PARAM_TOKEN, substituteParam)
  const resolvedDomain = entry.domain ? entry.domain.replace(PARAM_TOKEN, substituteParam) : null

  if (missing.length > 0) {
    throw new Error(
      `Missing required parameter(s) [${missing.join(', ')}] for route [${String(name)}].`,
    )
  }

  const query = new URLSearchParams()
  for (const [key, value] of Object.entries(remaining)) {
    if (value === undefined || value === null) continue
    query.append(key, String(value))
  }
  const qs = query.toString()
  const relative = qs ? `${path}?${qs}` : path

  if (resolvedDomain) {
    const protocol =
      typeof window !== 'undefined' && window.location?.protocol
        ? window.location.protocol
        : 'http:'
    return `${protocol}//${resolvedDomain}${relative}`
  }

  if (absolute && typeof window !== 'undefined' && window.location?.origin) {
    return `${window.location.origin}${relative}`
  }
  return relative
}

export function routeIs(pattern: string, currentName: string | null | undefined): boolean {
  if (!currentName) return false
  const escaped = pattern.replace(/[.+?^${}()|[\]\\]/g, '\\$&').replace(/\*/g, '.*')
  return new RegExp(`^${escaped}$`).test(currentName)
}

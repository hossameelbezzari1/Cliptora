/**
 * Pure TypeScript helpers for resolving public Laravel-style application config.
 *
 * Resolution precedence:
 *   1. Live server-shared Inertia `page.props.app` (updates immediately from `.env`)
 *   2. Build/dev-time Vite `import.meta.env.VITE_APP_*`
 *   3. Safe defaults
 */

export type AppPublicConfig = {
  name: string
  tagline: string
  slug: string
  version: string
  env: string
  debug: boolean
  url: string
  locale: string
  fallbackLocale: string
  timezone: string
  maxUploadMb: number
  maintenance: boolean
  supportEmail: string
}

export type PartialEnvInput = {
  VITE_APP_NAME?: string
  VITE_APP_TAGLINE?: string
  VITE_APP_VERSION?: string
  VITE_APP_ENV?: string
  VITE_APP_LOCALE?: string
}

export const DEFAULT_APP_CONFIG: AppPublicConfig = {
  name: 'Cliptora',
  tagline: 'AI Video Editor',
  slug: 'cliptora',
  version: '3.0.5',
  env: 'development',
  debug: true,
  url: 'http://localhost:5173',
  locale: 'en',
  fallbackLocale: 'en',
  timezone: 'UTC',
  maxUploadMb: 250,
  maintenance: false,
  supportEmail: '',
}

function cleanString(value: unknown): string | undefined {
  if (typeof value !== 'string') return undefined
  const trimmed = value.trim()
  return trimmed ? trimmed : undefined
}

function slugify(name: string): string {
  const slug = name.toLowerCase().replace(/[^a-z0-9]+/g, '-').replace(/^-+|-+$/g, '')
  return slug || DEFAULT_APP_CONFIG.slug
}

export function resolveAppConfig(
  sharedApp: unknown,
  envInput?: PartialEnvInput | null,
): AppPublicConfig {
  const shared =
    sharedApp && typeof sharedApp === 'object' && !Array.isArray(sharedApp)
      ? (sharedApp as Record<string, unknown>)
      : {}

  const name =
    cleanString(shared.name) ??
    cleanString(envInput?.VITE_APP_NAME) ??
    DEFAULT_APP_CONFIG.name

  const tagline =
    cleanString(shared.tagline) ??
    cleanString(envInput?.VITE_APP_TAGLINE) ??
    DEFAULT_APP_CONFIG.tagline

  const version =
    cleanString(shared.version) ??
    cleanString(envInput?.VITE_APP_VERSION) ??
    DEFAULT_APP_CONFIG.version

  const env =
    cleanString(shared.env) ??
    cleanString(envInput?.VITE_APP_ENV) ??
    DEFAULT_APP_CONFIG.env

  const locale =
    cleanString(shared.locale) ??
    cleanString(envInput?.VITE_APP_LOCALE) ??
    DEFAULT_APP_CONFIG.locale

  const fallbackLocale =
    cleanString(shared.fallbackLocale) ??
    DEFAULT_APP_CONFIG.fallbackLocale

  const slug = cleanString(shared.slug) ?? slugify(name)
  const url = cleanString(shared.url) ?? DEFAULT_APP_CONFIG.url
  const timezone = cleanString(shared.timezone) ?? DEFAULT_APP_CONFIG.timezone
  const supportEmail = typeof shared.supportEmail === 'string' ? shared.supportEmail.trim() : ''

  const debug =
    typeof shared.debug === 'boolean'
      ? shared.debug
      : env.toLowerCase() !== 'production'

  const maxUploadMb =
    typeof shared.maxUploadMb === 'number' && Number.isFinite(shared.maxUploadMb) && shared.maxUploadMb > 0
      ? shared.maxUploadMb
      : DEFAULT_APP_CONFIG.maxUploadMb

  const maintenance = typeof shared.maintenance === 'boolean' ? shared.maintenance : false

  return {
    name,
    tagline,
    slug,
    version,
    env,
    debug,
    url,
    locale,
    fallbackLocale,
    timezone,
    maxUploadMb,
    maintenance,
    supportEmail,
  }
}

export function formatAppTitle(section: string | undefined, appName: string): string {
  const cleanSection = cleanString(section)
  const cleanName = cleanString(appName) ?? DEFAULT_APP_CONFIG.name
  return cleanSection ? `${cleanSection} — ${cleanName}` : cleanName
}

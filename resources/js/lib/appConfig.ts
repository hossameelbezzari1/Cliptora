import { useMemo } from 'react'
import { useOptionalPage } from './inertia'
import {
  resolveAppConfig,
  type AppPublicConfig,
} from './appConfigCore'

export type { AppPublicConfig } from './appConfigCore'
export { formatAppTitle, resolveAppConfig } from './appConfigCore'

function viteEnvSnapshot() {
  return {
    VITE_APP_NAME: import.meta.env.VITE_APP_NAME,
    VITE_APP_TAGLINE: import.meta.env.VITE_APP_TAGLINE,
    VITE_APP_VERSION: import.meta.env.VITE_APP_VERSION,
    VITE_APP_ENV: import.meta.env.VITE_APP_ENV,
    VITE_APP_LOCALE: import.meta.env.VITE_APP_LOCALE,
  }
}

export function getAppConfig(sharedApp?: unknown): AppPublicConfig {
  return resolveAppConfig(sharedApp, viteEnvSnapshot())
}

export function useAppConfig(): AppPublicConfig {
  const page = useOptionalPage<{ app?: Partial<AppPublicConfig> }>()
  const sharedApp = page?.props?.app
  return useMemo(() => getAppConfig(sharedApp), [sharedApp])
}

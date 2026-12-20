import { useMemo } from 'react'
import { useOptionalPage } from './inertia'
import {
  resolveAppConfig,
  type AppPublicConfig,
} from './appConfigCore'

export type { AppBrandingConfig, AppPublicConfig } from './appConfigCore'
export { formatAppTitle, resolveAppConfig } from './appConfigCore'

function viteEnvSnapshot() {
  return {
    VITE_APP_NAME: import.meta.env.VITE_APP_NAME,
    VITE_APP_TAGLINE: import.meta.env.VITE_APP_TAGLINE,
    VITE_APP_DESCRIPTION: import.meta.env.VITE_APP_DESCRIPTION,
    VITE_APP_VERSION: import.meta.env.VITE_APP_VERSION,
    VITE_APP_ENV: import.meta.env.VITE_APP_ENV,
    VITE_APP_LOCALE: import.meta.env.VITE_APP_LOCALE,
    VITE_APP_LOGO: import.meta.env.VITE_APP_LOGO,
    VITE_APP_LOGO_DARK: import.meta.env.VITE_APP_LOGO_DARK,
    VITE_APP_FAVICON: import.meta.env.VITE_APP_FAVICON,
    VITE_APP_PRIMARY_COLOR: import.meta.env.VITE_APP_PRIMARY_COLOR,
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

export const useApp = useAppConfig

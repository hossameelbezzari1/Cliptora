/// <reference types="vite/client" />

interface ImportMetaEnv {
  readonly VITE_APP_NAME?: string
  readonly VITE_APP_TAGLINE?: string
  readonly VITE_APP_DESCRIPTION?: string
  readonly VITE_APP_VERSION?: string
  readonly VITE_APP_ENV?: string
  readonly VITE_APP_LOCALE?: string
  readonly VITE_APP_LOGO?: string
  readonly VITE_APP_LOGO_DARK?: string
  readonly VITE_APP_FAVICON?: string
  readonly VITE_APP_PRIMARY_COLOR?: string
}

interface ImportMeta {
  readonly env: ImportMetaEnv
}

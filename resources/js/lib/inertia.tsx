/**
 * CLIPTORA React client for Laravel-style `Inertia.render()`.
 *
 * - Automatically resolves React pages from `resources/js/pages/**\/*.tsx` via `import.meta.glob`
 *   so Python (`routes/web.py`) is the single source of truth for routes and views.
 * - Hydrates synchronously from `<script id="inertia-page">` on initial FastAPI HTML loads.
 * - Fetches JSON (`X-Inertia: true`) on SPA visits and during Vite dev mode.
 * - Exposes `@inertiajs/react`-compatible primitives: `usePage()`, `router`, and `<Link>`.
 */

import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useRef,
  useState,
  type AnchorHTMLAttributes,
  type ComponentType,
  type MouseEvent,
  type ReactNode,
} from 'react'
import { Route, Routes, useLocation, useNavigate } from 'react-router-dom'
import {
  extractPageComponent,
  isInertiaPagePayload,
  mergeInertiaProps,
  resolvePageModuleKey,
  sanitizeInternalUrl,
  type InertiaPage,
  type VisitOptions,
} from './inertiaCore'

export type { InertiaPage, VisitOptions } from './inertiaCore'

type PageComponent = ComponentType<Record<string, unknown>>

const pageModules = import.meta.glob<Record<string, unknown>>('../pages/**/*.tsx')
const availablePageKeys = Object.keys(pageModules)
const resolvedComponentCache = new Map<string, PageComponent>()

async function loadPageComponent(componentName: string): Promise<PageComponent> {
  const cached = resolvedComponentCache.get(componentName)
  if (cached) return cached

  const moduleKey = resolvePageModuleKey(componentName, availablePageKeys)
  if (!moduleKey) {
    throw new Error(`Inertia page component not found: ${componentName}`)
  }

  const loader = pageModules[moduleKey]
  const loaded = await loader()
  const Component = extractPageComponent<PageComponent>(loaded, componentName)
  if (!Component) {
    throw new Error(`Inertia page module "${moduleKey}" does not export a React component`)
  }

  resolvedComponentCache.set(componentName, Component)
  return Component
}

function readInitialPage(): InertiaPage | null {
  if (typeof document === 'undefined') return null
  const script = document.getElementById('inertia-page')
  if (!script?.textContent) return null
  try {
    const parsed: unknown = JSON.parse(script.textContent)
    return isInertiaPagePayload(parsed) ? parsed : null
  } catch (error) {
    console.error('Failed to parse initial Inertia page payload:', error)
    return null
  }
}

type InertiaContextValue = {
  page: InertiaPage | null
  Component: PageComponent | null
  loading: boolean
  error: string | null
  visit: (url: string, options?: VisitOptions) => Promise<void>
  reload: (options?: Pick<VisitOptions, 'only' | 'preserveScroll'>) => Promise<void>
}

const InertiaContext = createContext<InertiaContextValue | null>(null)

type RouterBridge = {
  visit: (url: string, options?: VisitOptions) => Promise<void>
  reload: (options?: Pick<VisitOptions, 'only' | 'preserveScroll'>) => Promise<void>
}

let activeRouterBridge: RouterBridge | null = null

export const router = {
  visit(url: string, options?: VisitOptions): Promise<void> {
    if (!activeRouterBridge) {
      window.location.assign(sanitizeInternalUrl(url))
      return Promise.resolve()
    }
    return activeRouterBridge.visit(url, options)
  },
  get(url: string, options?: VisitOptions): Promise<void> {
    return router.visit(url, options)
  },
  reload(options?: Pick<VisitOptions, 'only' | 'preserveScroll'>): Promise<void> {
    if (!activeRouterBridge) {
      window.location.reload()
      return Promise.resolve()
    }
    return activeRouterBridge.reload(options)
  },
}

export function InertiaProvider({ children }: { children: ReactNode }) {
  const initialPage = useMemo(() => readInitialPage(), [])
  const [page, setPage] = useState<InertiaPage | null>(initialPage)
  const [Component, setComponent] = useState<PageComponent | null>(null)
  const [loading, setLoading] = useState<boolean>(true)
  const [error, setError] = useState<string | null>(null)

  const location = useLocation()
  const navigate = useNavigate()
  const currentLocationUrl = `${location.pathname}${location.search}`

  const pageRef = useRef<InertiaPage | null>(page)
  pageRef.current = page

  const syncedUrlRef = useRef<string | null>(initialPage ? initialPage.url : null)
  const abortRef = useRef<AbortController | null>(null)
  const visitCounterRef = useRef(0)

  const applyPage = useCallback(
    async (nextPage: InertiaPage, options?: VisitOptions) => {
      const targetComponent = await loadPageComponent(nextPage.component)

      setPage(prev => {
        const mergedProps =
          prev && prev.component === nextPage.component
            ? mergeInertiaProps(prev.props, nextPage.props, options?.only)
            : nextPage.props
        return {
          ...nextPage,
          props: mergedProps,
        }
      })
      setComponent(() => targetComponent)
      setError(null)
      setLoading(false)

      if (typeof nextPage.props.title === 'string' && nextPage.props.title.trim()) {
        document.title = nextPage.props.title
      }

      if (!options?.preserveScroll) {
        window.scrollTo({ top: 0, left: 0 })
      }
    },
    [],
  )

  // Hydrate initial server-rendered page component on mount (production / direct FastAPI).
  useEffect(() => {
    if (!initialPage) return
    let cancelled = false
    void loadPageComponent(initialPage.component)
      .then(targetComponent => {
        if (cancelled) return
        setComponent(() => targetComponent)
        setLoading(false)
      })
      .catch((err: unknown) => {
        if (cancelled) return
        setError(err instanceof Error ? err.message : String(err))
        setLoading(false)
      })
    return () => {
      cancelled = true
    }
  }, [initialPage])

  const fetchInertiaUrl = useCallback(
    async (targetUrl: string, options?: VisitOptions) => {
      const cleanUrl = sanitizeInternalUrl(targetUrl)
      const requestSeq = ++visitCounterRef.current

      abortRef.current?.abort()
      const controller = new AbortController()
      abortRef.current = controller

      const headers: Record<string, string> = {
        Accept: 'application/json',
        'X-Inertia': 'true',
      }

      const active = pageRef.current
      if (active?.version) {
        headers['X-Inertia-Version'] = active.version
      }
      if (options?.only?.length && active?.component) {
        headers['X-Inertia-Partial-Component'] = active.component
        headers['X-Inertia-Partial-Data'] = options.only.join(',')
      }

      if (!active) {
        setLoading(true)
      }

      try {
        const response = await fetch(cleanUrl, {
          method: 'GET',
          headers,
          credentials: 'include',
          signal: controller.signal,
        })

        if (requestSeq !== visitCounterRef.current) return

        // Asset version mismatch or forced full-page redirect.
        if (response.status === 409) {
          const locationHeader = response.headers.get('X-Inertia-Location')
          window.location.assign(locationHeader || cleanUrl)
          return
        }

        const isInertiaResponse = response.headers.get('X-Inertia')?.toLowerCase() === 'true'
        if (!isInertiaResponse) {
          window.location.assign(response.url || cleanUrl)
          return
        }

        const payload: unknown = await response.json()
        if (!isInertiaPagePayload(payload)) {
          throw new Error('Server returned an invalid Inertia page payload.')
        }

        if (requestSeq !== visitCounterRef.current) return

        const resolvedUrl = sanitizeInternalUrl(payload.url)
        syncedUrlRef.current = resolvedUrl

        // Keep browser URL synchronized if FastAPI redirected (e.g. /dashboard -> /login).
        if (resolvedUrl !== `${window.location.pathname}${window.location.search}`) {
          navigate(resolvedUrl, { replace: options?.replace ?? true })
        }

        await applyPage(payload, options)
      } catch (err: unknown) {
        if (controller.signal.aborted) return
        console.error('Inertia navigation error:', err)
        setError(err instanceof Error ? err.message : 'Unable to load page.')
        setLoading(false)
      }
    },
    [applyPage, navigate],
  )

  const visit = useCallback(
    async (url: string, options?: VisitOptions) => {
      const cleanUrl = sanitizeInternalUrl(url)
      syncedUrlRef.current = cleanUrl
      if (cleanUrl !== `${window.location.pathname}${window.location.search}`) {
        navigate(cleanUrl, { replace: options?.replace })
      }
      await fetchInertiaUrl(cleanUrl, options)
    },
    [fetchInertiaUrl, navigate],
  )

  const reload = useCallback(
    async (options?: Pick<VisitOptions, 'only' | 'preserveScroll'>) => {
      const current = `${window.location.pathname}${window.location.search}` || '/'
      await fetchInertiaUrl(current, { ...options, replace: true, preserveScroll: options?.preserveScroll ?? true })
    },
    [fetchInertiaUrl],
  )

  useEffect(() => {
    activeRouterBridge = { visit, reload }
    return () => {
      if (activeRouterBridge?.visit === visit) {
        activeRouterBridge = null
      }
    }
  }, [visit, reload])

  // Sync automatically on Vite dev boot (no #inertia-page) or React Router Link/navigate() changes.
  useEffect(() => {
    if (syncedUrlRef.current === currentLocationUrl) {
      return
    }
    syncedUrlRef.current = currentLocationUrl
    void fetchInertiaUrl(currentLocationUrl, { preserveScroll: false })
  }, [currentLocationUrl, fetchInertiaUrl])

  const value = useMemo<InertiaContextValue>(
    () => ({
      page,
      Component,
      loading,
      error,
      visit,
      reload,
    }),
    [page, Component, loading, error, visit, reload],
  )

  return <InertiaContext.Provider value={value}>{children}</InertiaContext.Provider>
}

export function useOptionalPage<TProps extends Record<string, unknown> = Record<string, unknown>>() {
  const ctx = useContext(InertiaContext)
  if (!ctx) return null
  return {
    component: ctx.page?.component ?? '',
    props: (ctx.page?.props ?? {}) as TProps,
    url: ctx.page?.url ?? '/',
    version: ctx.page?.version ?? '',
    route: ctx.page?.route ?? null,
    params: ctx.page?.params ?? {},
    loading: ctx.loading,
  }
}

export function usePage<TProps extends Record<string, unknown> = Record<string, unknown>>() {
  const ctx = useContext(InertiaContext)
  if (!ctx) {
    throw new Error('usePage() must be used inside <InertiaProvider>')
  }
  return {
    component: ctx.page?.component ?? '',
    props: (ctx.page?.props ?? {}) as TProps,
    url: ctx.page?.url ?? '/',
    version: ctx.page?.version ?? '',
    route: ctx.page?.route ?? null,
    params: ctx.page?.params ?? {},
    loading: ctx.loading,
  }
}

export function InertiaView() {
  const ctx = useContext(InertiaContext)
  if (!ctx) {
    throw new Error('<InertiaView /> must be used inside <InertiaProvider>')
  }

  const { page, Component, loading, error } = ctx

  if (error) {
    return (
      <div className="grid min-h-dvh place-items-center bg-cl-bg p-6 text-center dark:bg-cl-dark-bg">
        <div className="max-w-md space-y-3 rounded-2xl border border-cl-line bg-cl-panel p-6 dark:border-cl-dark-line dark:bg-cl-dark-panel">
          <h1 className="text-lg font-bold">Unable to render view</h1>
          <p className="text-sm text-cl-muted dark:text-cl-dark-muted">{error}</p>
          <button
            type="button"
            onClick={() => window.location.reload()}
            className="rounded-xl bg-cl-purple px-4 py-2 text-sm font-semibold text-white"
          >
            Reload page
          </button>
        </div>
      </div>
    )
  }

  if (loading || !page || !Component) {
    const appProp = page?.props?.app as { name?: unknown } | undefined
    const appName =
      (typeof appProp?.name === 'string' && appProp.name.trim()) ||
      import.meta.env.VITE_APP_NAME ||
      'Application'
    return (
      <div role="status" className="grid min-h-dvh place-items-center bg-cl-bg text-sm text-cl-muted dark:bg-cl-dark-bg dark:text-cl-dark-muted">
        Loading {appName}…
      </div>
    )
  }

  const element = <Component {...page.props} />
  const routePattern = page.route || null

  return (
    <Routes>
      {routePattern ? <Route path={routePattern} element={element} /> : null}
      <Route path="*" element={element} />
    </Routes>
  )
}

type InertiaLinkProps = Omit<AnchorHTMLAttributes<HTMLAnchorElement>, 'href'> & {
  href: string
  replace?: boolean
  preserveScroll?: boolean
  only?: string[]
}

export function Link({
  href,
  replace,
  preserveScroll,
  only,
  onClick,
  target,
  ...rest
}: InertiaLinkProps) {
  const handleClick = (event: MouseEvent<HTMLAnchorElement>) => {
    onClick?.(event)
    if (
      event.defaultPrevented ||
      event.button !== 0 ||
      event.metaKey ||
      event.altKey ||
      event.ctrlKey ||
      event.shiftKey ||
      (target && target !== '_self')
    ) {
      return
    }
    event.preventDefault()
    void router.visit(href, { replace, preserveScroll, only })
  }

  return <a href={href} target={target} onClick={handleClick} {...rest} />
}

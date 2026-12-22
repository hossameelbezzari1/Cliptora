export type WorkflowBackIcon = 'home' | 'back'

export type WorkflowBackTarget = {
  path: string
  label: string
  title: string
  icon: WorkflowBackIcon
}

export type WorkflowNavigationState = {
  from?: string
}

type ResolveWorkflowBackTargetInput = {
  projectId: number | null
  elementId?: string | null
  fromParam?: string | null
  locationState?: unknown
  referrer?: string
  origin?: string
}

const HOME_TARGET: WorkflowBackTarget = {
  path: '/dashboard',
  label: 'Home',
  title: 'Go to Home',
  icon: 'home',
}

function isWorkflowPath(pathname: string): boolean {
  return (
    /^\/workflows(?:\/|$)/i.test(pathname) ||
    /^\/projects\/\d+\/workflows(?:\/|$)/i.test(pathname)
  )
}

function resolveFromInternalPath(
  rawPath: string,
  projectId: number | null,
): WorkflowBackTarget | null {
  const trimmed = rawPath.trim()
  if (!trimmed.startsWith('/') || trimmed.startsWith('//')) return null

  let parsed: URL
  try {
    parsed = new URL(trimmed, 'http://cliptora.local')
  } catch {
    return null
  }

  const pathname = parsed.pathname.replace(/\/+$/, '') || '/'
  if (isWorkflowPath(pathname)) return null

  const fullPath = `${pathname}${parsed.search}`

  if (/^\/projects\/\d+\/editor$/i.test(pathname)) {
    return {
      path: fullPath,
      label: 'Video Editor',
      title: 'Back to Video Editor',
      icon: 'back',
    }
  }

  if (/^\/projects\/\d+\/ai-studio$/i.test(pathname)) {
    return {
      path: fullPath,
      label: 'AI Studio',
      title: 'Back to AI Studio',
      icon: 'back',
    }
  }

  if (pathname === '/dashboard' || pathname === '/') {
    const tab = parsed.searchParams.get('tab')
    if (tab === 'workflows') {
      return {
        path: '/dashboard?tab=workflows',
        label: 'Workflows',
        title: 'Back to Workflows',
        icon: 'back',
      }
    }
    if (tab === 'projects') {
      return {
        path: '/dashboard?tab=projects',
        label: 'Projects',
        title: 'Back to Projects',
        icon: 'back',
      }
    }
    return {
      path: '/dashboard',
      label: 'Dashboard',
      title: 'Back to Dashboard',
      icon: 'back',
    }
  }

  if (pathname === '/settings/telegram') {
    return {
      path: fullPath,
      label: 'Telegram',
      title: 'Back to Telegram Settings',
      icon: 'back',
    }
  }

  if (pathname === '/settings') {
    return {
      path: fullPath,
      label: 'Settings',
      title: 'Back to Settings',
      icon: 'back',
    }
  }

  if (pathname === '/profile') {
    return {
      path: fullPath,
      label: 'Profile',
      title: 'Back to Profile',
      icon: 'back',
    }
  }

  if (projectId !== null && pathname === `/projects/${projectId}`) {
    return {
      path: `/projects/${projectId}/editor`,
      label: 'Video Editor',
      title: 'Back to Video Editor',
      icon: 'back',
    }
  }

  return null
}

function resolveFromShorthand(
  value: string,
  projectId: number | null,
): WorkflowBackTarget | null {
  const normalized = value.trim().toLowerCase()
  if (!normalized) return null

  if (normalized.startsWith('/')) {
    return resolveFromInternalPath(value, projectId)
  }

  switch (normalized) {
    case 'editor':
    case 'timeline':
    case 'video-editor':
    case 'videoeditor':
      return projectId !== null
        ? {
            path: `/projects/${projectId}/editor`,
            label: 'Video Editor',
            title: 'Back to Video Editor',
            icon: 'back',
          }
        : null
    case 'ai-studio':
    case 'aistudio':
      return projectId !== null
        ? {
            path: `/projects/${projectId}/ai-studio`,
            label: 'AI Studio',
            title: 'Back to AI Studio',
            icon: 'back',
          }
        : null
    case 'workflows':
      return {
        path: '/dashboard?tab=workflows',
        label: 'Workflows',
        title: 'Back to Workflows',
        icon: 'back',
      }
    case 'projects':
      return {
        path: '/dashboard?tab=projects',
        label: 'Projects',
        title: 'Back to Projects',
        icon: 'back',
      }
    case 'dashboard':
      return {
        path: '/dashboard',
        label: 'Dashboard',
        title: 'Back to Dashboard',
        icon: 'back',
      }
    case 'settings':
      return {
        path: '/settings',
        label: 'Settings',
        title: 'Back to Settings',
        icon: 'back',
      }
    case 'telegram':
      return {
        path: '/settings/telegram',
        label: 'Telegram',
        title: 'Back to Telegram Settings',
        icon: 'back',
      }
    case 'profile':
      return {
        path: '/profile',
        label: 'Profile',
        title: 'Back to Profile',
        icon: 'back',
      }
    case 'home':
      return HOME_TARGET
    default:
      return null
  }
}

function extractReferrerPath(referrer?: string, origin?: string): string | null {
  if (!referrer || !origin) return null
  try {
    const refUrl = new URL(referrer)
    if (refUrl.origin !== origin) return null
    return `${refUrl.pathname}${refUrl.search}`
  } catch {
    return null
  }
}

function readStateFrom(locationState: unknown): string | null {
  if (!locationState || typeof locationState !== 'object') return null
  const value = (locationState as WorkflowNavigationState).from
  return typeof value === 'string' && value.trim() ? value : null
}

/**
 * Resolve the top-left workflow header button based on how the user entered
 * the workflow page:
 * - Linked timeline element / Video Editor -> ArrowLeft + "Video Editor"
 * - Explicit `?from=...` or SPA navigation state -> ArrowLeft + source page
 * - Same-origin `document.referrer` (non-workflow page) -> ArrowLeft + source page
 * - Direct visit (no source) -> Home icon + "Home"
 */
export function resolveWorkflowBackTarget({
  projectId,
  elementId,
  fromParam,
  locationState,
  referrer = typeof document !== 'undefined' ? document.referrer : '',
  origin = typeof window !== 'undefined' ? window.location.origin : '',
}: ResolveWorkflowBackTargetInput): WorkflowBackTarget {
  if (elementId && projectId !== null) {
    return {
      path: `/projects/${projectId}/editor`,
      label: 'Video Editor',
      title: 'Back to Video Editor',
      icon: 'back',
    }
  }

  if (fromParam) {
    const fromQuery = resolveFromShorthand(fromParam, projectId)
    if (fromQuery) return fromQuery
  }

  const stateFrom = readStateFrom(locationState)
  if (stateFrom) {
    const fromState = resolveFromShorthand(stateFrom, projectId)
    if (fromState) return fromState
  }

  const refPath = extractReferrerPath(referrer, origin)
  if (refPath) {
    const fromReferrer = resolveFromInternalPath(refPath, projectId)
    if (fromReferrer) return fromReferrer
  }

  return HOME_TARGET
}

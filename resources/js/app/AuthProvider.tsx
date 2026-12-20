import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useMemo,
  useRef,
  useState,
  type ReactNode,
} from 'react'

import {
  Navigate,
  useLocation,
} from 'react-router-dom'

import {
  api,
  ApiError,
  resetCsrf,
} from '../lib/api'
import { useAppConfig } from '../lib/appConfig'
import { usePage } from '../lib/inertia'
import type { User } from '../types'

type AuthProps = {
  auth?: {
    user: User | null
  }
}

type AuthValue = {
  user: User | null
  loading: boolean
  refresh: () => Promise<User | null>
  logout: () => Promise<void>
}

const Context = createContext<AuthValue | null>(null)

export function AuthProvider({
  children,
}: {
  children: ReactNode
}) {
  const { props, loading: pageLoading } = usePage<AuthProps>()
  const hasSharedAuth = props.auth !== undefined
  const sharedUser = props.auth?.user ?? null

  const [user, setUser] = useState<User | null>(sharedUser)
  const [loading, setLoading] = useState<boolean>(!hasSharedAuth)

  const requestId = useRef(0)

  // Synchronize auth state automatically whenever Python's Inertia.render() shares `auth.user`.
  useEffect(() => {
    if (hasSharedAuth) {
      setUser(sharedUser)
      setLoading(false)
    }
  }, [hasSharedAuth, sharedUser])

  const refresh = useCallback(async (): Promise<User | null> => {
    const currentRequest = ++requestId.current

    try {
      const authenticatedUser = await api<User>('/auth/me')

      if (
        !authenticatedUser ||
        typeof authenticatedUser.id !== 'number' ||
        typeof authenticatedUser.email !== 'string'
      ) {
        throw new Error(
          'Authentication API returned an invalid user response.'
        )
      }

      if (currentRequest === requestId.current) {
        setUser(authenticatedUser)
      }

      return authenticatedUser
    } catch (error) {
      if (currentRequest === requestId.current) {
        setUser(null)
      }

      if (error instanceof ApiError && error.status === 401) {
        return null
      }

      throw error
    } finally {
      if (currentRequest === requestId.current) {
        setLoading(false)
      }
    }
  }, [])

  // Fallback to /api/v1/auth/me only if a custom Inertia route did not share `auth`.
  useEffect(() => {
    if (pageLoading || hasSharedAuth) return
    void refresh().catch((error: unknown) => {
      console.error('CLIPTORA authentication error:', error)
    })
  }, [pageLoading, hasSharedAuth, refresh])

  const logout = useCallback(async (): Promise<void> => {
    await api('/auth/logout', {
      method: 'POST',
    })

    requestId.current += 1

    resetCsrf()
    setUser(null)
    setLoading(false)
  }, [])

  const value = useMemo<AuthValue>(
    () => ({
      user,
      loading,
      refresh,
      logout,
    }),
    [user, loading, refresh, logout]
  )

  return (
    <Context.Provider value={value}>
      {children}
    </Context.Provider>
  )
}

export function useAuth(): AuthValue {
  const context = useContext(Context)

  if (!context) {
    throw new Error('AuthProvider missing')
  }

  return context
}

export function Protected({
  children,
}: {
  children: ReactNode
}) {
  const { user, loading } = useAuth()
  const app = useAppConfig()
  const location = useLocation()

  if (loading) {
    return (
      <div className="grid min-h-screen place-items-center bg-cl-bg dark:bg-cl-dark-bg text-cl-muted dark:text-cl-dark-muted">
        <div className="loading-pulse text-xl">
          Loading {app.name}…
        </div>
      </div>
    )
  }

  if (!user) {
    return (
      <Navigate
        to="/login"
        state={{
          from: location.pathname + location.search + location.hash,
        }}
        replace
      />
    )
  }

  return <>{children}</>
}

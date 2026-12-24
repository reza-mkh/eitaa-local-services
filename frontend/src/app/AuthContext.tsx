
import {
  useCallback,
  useEffect,
  useState,
  type ReactNode,
} from 'react'
import axios from 'axios'

import {
  getCurrentUser,
  initializeCsrf,
  loginWithEitaa,
  type AuthUser,
} from '../services/auth'

import type { AuthStatus } from '../types/auth'

import { AuthContext } from './auth-context'


function isUnauthenticated(error: unknown): boolean {
  return (
    axios.isAxiosError(error) &&
    [401, 403].includes(error.response?.status ?? 0)
  )
}

interface AuthProviderProps {
  children: ReactNode
}

export function AuthProvider({ children }: AuthProviderProps) {
  const [user, setUser] = useState<AuthUser | null>(null)
  const [status, setStatus] = useState<AuthStatus>('loading')

  const refreshUser = useCallback(async () => {
    try {
      const currentUser = await getCurrentUser()

      setUser(currentUser)
      setStatus('authenticated')
    } catch (error) {
      if (isUnauthenticated(error)) {
        setUser(null)
        setStatus('unauthenticated')
        return
      }

      setStatus('error')
      throw error
    }
  }, [])

  const login = useCallback(async (initData: string) => {
    setStatus('loading')

    try {
      await loginWithEitaa(initData)
    } catch (error) {
      setUser(null)
      setStatus('unauthenticated')
      throw error
    }

    // اگر ورود موفق بود ولی دریافت اطلاعات کاربر شکست خورد،
    // refreshUser وضعیت error را به‌درستی حفظ می‌کند.
    await refreshUser()
  }, [refreshUser])

  useEffect(() => {
    let cancelled = false

    async function initialize() {
      try {
        await initializeCsrf()

        const currentUser = await getCurrentUser()

        if (!cancelled) {
          setUser(currentUser)
          setStatus('authenticated')
        }
      } catch (error) {
        if (cancelled) return

        if (isUnauthenticated(error)) {
          setUser(null)
          setStatus('unauthenticated')
        } else {
          setStatus('error')
        }
      }
    }

    void initialize()

    return () => {
      cancelled = true
    }
  }, [])

  return (
    <AuthContext.Provider
      value={{
        user,
        status,
        login,
        refreshUser,
      }}
    >
      {children}
    </AuthContext.Provider>
  )
}

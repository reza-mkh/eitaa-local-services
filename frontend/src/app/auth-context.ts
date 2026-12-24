import { createContext } from 'react'

import type { AuthUser } from '../services/auth'
import type { AuthStatus } from '../types/auth'

export interface AuthContextValue {
  user: AuthUser | null
  status: AuthStatus
  login: (initData: string) => Promise<void>
  refreshUser: () => Promise<void>
}

export const AuthContext = createContext<AuthContextValue | null>(null)

import { api } from './api'

export type UserRole = 'customer' | 'specialist'

export interface AuthUser {
  id: string
  first_name: string
  last_name: string
  roles: UserRole[]
}

interface EitaaLoginResponse {
  detail: string
  user: {
    id: string
    first_name: string
    last_name: string
  }
}

export async function initializeCsrf(): Promise<void> {
  await api.get('/accounts/csrf/')
}

export async function getCurrentUser(): Promise<AuthUser> {
  const response = await api.get<AuthUser>('/accounts/me/')
  return response.data
}

export async function loginWithEitaa(
  initData: string,
): Promise<EitaaLoginResponse> {
  await initializeCsrf()

  const response = await api.post<EitaaLoginResponse>(
    '/accounts/auth/eitaa/',
    { init_data: initData },
  )

  return response.data
}

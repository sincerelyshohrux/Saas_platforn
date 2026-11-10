import { api, refreshAccessToken } from '@/shared/api/client'

import { useAuthStore } from './store'
import type { AuthUser } from './types'

/**
 * Restore the session before routes render: refresh cookie → access token → /auth/me/.
 * Any failure (no cookie, expired, endpoint unavailable) leaves the app anonymous.
 */
export async function bootstrapSession(): Promise<void> {
  const store = useAuthStore.getState()
  try {
    const access = await refreshAccessToken()
    const { data } = await api.get<AuthUser>('/auth/me/')
    store.setSession(access, data)
  } catch {
    store.clear()
  }
}

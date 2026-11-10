import { create } from 'zustand'

import { applyLanguage } from '@/shared/i18n/language'

import type { AuthUser } from './types'

export type AuthStatus = 'loading' | 'authenticated' | 'anonymous'

interface AuthState {
  status: AuthStatus
  /** Access token lives in memory only. The refresh token is an httpOnly cookie. */
  accessToken: string | null
  user: AuthUser | null
  setAccessToken: (token: string) => void
  setSession: (token: string, user: AuthUser) => void
  setUser: (user: AuthUser) => void
  /** Apply server-reported state changes (e.g. 403 shop_blocked) without refetching /auth/me/. */
  patchUser: (patch: Partial<AuthUser>) => void
  clear: () => void
}

export const useAuthStore = create<AuthState>((set) => ({
  status: 'loading',
  accessToken: null,
  user: null,
  setAccessToken: (accessToken) => set({ accessToken }),
  setSession: (accessToken, user) => {
    set({ accessToken, user, status: 'authenticated' })
    void applyLanguage(user.language)
  },
  setUser: (user) => set({ user }),
  patchUser: (patch) => set((state) => (state.user ? { user: { ...state.user, ...patch } } : state)),
  clear: () => set({ accessToken: null, user: null, status: 'anonymous' }),
}))

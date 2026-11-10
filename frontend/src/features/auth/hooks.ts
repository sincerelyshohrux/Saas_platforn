import { useQueryClient } from '@tanstack/react-query'
import { useCallback } from 'react'
import { useNavigate } from 'react-router'

import { logout } from './api'
import { useAuthStore } from './store'

/** Logout: blacklist the refresh cookie, drop the in-memory token and every cached query. */
export function useLogout(): () => Promise<void> {
  const queryClient = useQueryClient()
  const navigate = useNavigate()
  return useCallback(async () => {
    try {
      await logout()
    } catch {
      // Even if the server call fails, the local session must end.
    }
    useAuthStore.getState().clear()
    queryClient.clear()
    await navigate('/login', { replace: true })
  }, [navigate, queryClient])
}

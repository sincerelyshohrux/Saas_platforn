import type { ReactNode } from 'react'
import { Navigate, useLocation } from 'react-router'

import { useAuthStore } from '@/features/auth/store'
import type { Role } from '@/shared/api/types'
import { FullPageSpinner } from '@/shared/ui/Spinner'

import { homePathFor } from './homePath'

/**
 * Requires a session. Enforces, in order: forced password change, blocked shop,
 * expired subscription (agents/customers only; shop admins get a read-only banner).
 */
export function RequireAuth({ children }: { children: ReactNode }) {
  const status = useAuthStore((state) => state.status)
  const user = useAuthStore((state) => state.user)
  const location = useLocation()

  if (status === 'loading') return <FullPageSpinner />
  if (status === 'anonymous' || !user) {
    return <Navigate to="/login" replace state={{ from: location.pathname }} />
  }
  if (user.must_change_password) {
    return location.pathname === '/change-password' ? children : <Navigate to="/change-password" replace />
  }
  if (location.pathname === '/change-password') return children
  if (!user.shop_is_active) return <Navigate to="/blocked" replace />
  if (user.subscription_expired && user.role !== 'SHOP_ADMIN') {
    return <Navigate to="/subscription-expired" replace />
  }
  return children
}

export function RequireRole({ roles, children }: { roles: readonly Role[]; children: ReactNode }) {
  const user = useAuthStore((state) => state.user)
  if (!user || !roles.includes(user.role)) return <Navigate to="/403" replace />
  return children
}

/** /login for anonymous users only; signed-in users go to their home page. */
export function AnonymousOnly({ children }: { children: ReactNode }) {
  const status = useAuthStore((state) => state.status)
  const user = useAuthStore((state) => state.user)
  if (status === 'loading') return <FullPageSpinner />
  if (status === 'authenticated' && user) return <Navigate to={homePathFor(user.role)} replace />
  return children
}

/** "/": signed-in users go to their home page; visitors see `anonymous` (the landing page) or /login. */
export function RootRedirect({ anonymous }: { anonymous?: ReactNode }) {
  const status = useAuthStore((state) => state.status)
  const user = useAuthStore((state) => state.user)
  if (status === 'loading') return <FullPageSpinner />
  if (user) return <Navigate to={homePathFor(user.role)} replace />
  return anonymous ?? <Navigate to="/login" replace />
}

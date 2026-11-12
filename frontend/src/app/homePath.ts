import type { Role } from '@/shared/api/types'

/** Home path for a role (used after login and by "/"). */
export function homePathFor(role: Role): string {
  switch (role) {
    case 'SUPER_ADMIN':
      return '/admin'
    case 'SHOP_ADMIN':
    case 'AGENT':
      return '/shop'
    case 'DRIVER':
      return '/driver'
    case 'CUSTOMER':
      return '/403'
  }
}

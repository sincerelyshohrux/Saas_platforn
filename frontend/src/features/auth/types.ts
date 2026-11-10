import type { IsoDateTime, Role, Uuid } from '@/shared/api/types'

export interface AuthUser {
  id: Uuid
  username: string
  full_name: string
  role: Role
  shop_id: Uuid | null
  shop_name: string | null
  shop_is_active: boolean
  plan_expires_at: IsoDateTime | null
  subscription_expired: boolean
  subscription_read_only: boolean
  must_change_password: boolean
  language: 'uz' | 'ru' | 'en'
}

export interface LoginResponse {
  access: string
  user: AuthUser
}

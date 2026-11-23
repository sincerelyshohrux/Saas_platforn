import type { AuthUser } from '@/features/auth/types'
import type { Region } from '@/features/admin/types'
import { api } from '@/shared/api/client'
import type { IsoDateTime, Uuid } from '@/shared/api/types'
import type { Language } from '@/shared/i18n/language'

export interface ShopSettings {
  id: Uuid
  name: string
  slug: string
  phone: string
  region: Region | ''
  region_display: string
  address: string
  latitude: string | null
  longitude: string | null
  plan_expires_at: IsoDateTime | null
  /** Days a new debt has before it is due. */
  debt_term_days: number
  /** Telegram reminders to linked customers before and after the due date. */
  debt_reminders_enabled: boolean
  /** Evening summary to linked shop admins in Telegram. */
  daily_report_enabled: boolean
}

export interface ShopSettingsInput {
  phone?: string
  region?: Region | ''
  address?: string
  latitude?: string | null
  longitude?: string | null
  debt_term_days?: number
  debt_reminders_enabled?: boolean
  daily_report_enabled?: boolean
}

export async function updateProfile(input: { full_name?: string; language?: Language }): Promise<AuthUser> {
  const { data } = await api.patch<AuthUser>('/auth/me/', input)
  return data
}

export async function getShopSettings(): Promise<ShopSettings> {
  const { data } = await api.get<ShopSettings>('/shop/settings/')
  return data
}

export async function updateShopSettings(input: ShopSettingsInput): Promise<ShopSettings> {
  const { data } = await api.patch<ShopSettings>('/shop/settings/', input)
  return data
}

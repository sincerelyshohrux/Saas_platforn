import { api } from '@/shared/api/client'
import type { CursorPage, Paginated, Uuid } from '@/shared/api/types'

import type {
  AuditEntry,
  AuditParams,
  ExtendSubscriptionInput,
  PlatformOverview,
  MySubscription,
  Pricing,
  PricingInput,
  Shop,
  ShopCreateInput,
  ShopCreateResponse,
  ShopFields,
  ShopListParams,
} from './types'

/** Drop undefined/empty values: the API must never receive empty filter params. */
export function cleanParams<T extends object>(params: T): Partial<T> {
  return Object.fromEntries(
    Object.entries(params).filter(([, value]) => value !== undefined && value !== null && value !== ''),
  ) as Partial<T>
}

export async function listShops(params: ShopListParams): Promise<Paginated<Shop>> {
  const { data } = await api.get<Paginated<Shop>>('/admin/shops/', { params: cleanParams(params) })
  return data
}

export async function createShop(input: ShopCreateInput): Promise<ShopCreateResponse> {
  const { data } = await api.post<ShopCreateResponse>('/admin/shops/', input)
  return data
}

export async function updateShop(id: Uuid, input: ShopFields): Promise<Shop> {
  const { data } = await api.patch<Shop>(`/admin/shops/${id}/`, input)
  return data
}

export async function resetShopPassword(id: Uuid): Promise<string> {
  const { data } = await api.post<{ temp_password: string }>(`/admin/shops/${id}/reset-password/`)
  return data.temp_password
}

export async function toggleShopActive(id: Uuid): Promise<boolean> {
  const { data } = await api.post<{ is_active: boolean }>(`/admin/shops/${id}/toggle-active/`)
  return data.is_active
}

export async function extendSubscription(id: Uuid, input: ExtendSubscriptionInput): Promise<Shop> {
  const { data } = await api.post<Shop>(`/admin/shops/${id}/subscription/`, cleanParams(input))
  return data
}

export async function getPricing(): Promise<Pricing> {
  const { data } = await api.get<Pricing>('/admin/pricing/')
  return data
}

export async function updatePricing(input: Partial<PricingInput>): Promise<Pricing> {
  const { data } = await api.patch<Pricing>('/admin/pricing/', input)
  return data
}

export async function giftDays(id: Uuid, input: { days: number; note?: string }): Promise<Shop> {
  const { data } = await api.post<Shop>(`/admin/shops/${id}/gift-days/`, cleanParams(input))
  return data
}

export async function getMySubscription(): Promise<MySubscription> {
  const { data } = await api.get<MySubscription>('/shop/subscription/')
  return data
}

export async function getOverview(): Promise<PlatformOverview> {
  const { data } = await api.get<PlatformOverview>('/admin/overview/')
  return data
}

export async function listAuditLogs(
  params: AuditParams,
  cursor: string | null,
): Promise<CursorPage<AuditEntry>> {
  const { data } = await api.get<CursorPage<AuditEntry>>('/admin/audit-logs/', {
    params: cleanParams({ ...params, cursor: cursor ?? undefined }),
  })
  return data
}

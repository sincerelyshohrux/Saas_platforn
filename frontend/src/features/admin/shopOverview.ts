import { useQuery } from '@tanstack/react-query'

import type {
  AnalyticsSummary,
  MonthlyRow,
  SourceRow,
  TopCustomer,
  TopProduct,
} from '@/features/analytics/types'
import type { OrderListItem } from '@/features/orders/types'
import type { CatalogStats } from '@/features/products/types'
import { api } from '@/shared/api/client'
import type { IsoDateTime, Money, Uuid } from '@/shared/api/types'

import type { Shop } from './types'

export interface StaffMember {
  id: Uuid
  username: string
  name: string
  role: 'SHOP_ADMIN' | 'AGENT' | 'DRIVER'
  is_active: boolean
  last_login: IsoDateTime | null
  telegram_linked: boolean
}

export interface ShopOverview {
  shop: Shop
  summary: AnalyticsSummary
  monthly: MonthlyRow[]
  top_products: TopProduct[]
  top_customers: TopCustomer[]
  sources: SourceRow[]
  receivables: {
    customers: number
    active_customers: number
    debtors: number
    debt_total: Money
    advance_total: Money
  }
  catalog: CatalogStats
  orders_total: number
  last_order_at: IsoDateTime | null
  last_activity_at: IsoDateTime | null
  recent_orders: OrderListItem[]
  staff: StaffMember[]
  telegram_enabled: boolean
}

export async function getShopOverview(id: Uuid, month?: string): Promise<ShopOverview> {
  const { data } = await api.get<ShopOverview>(`/admin/shops/${id}/overview/`, {
    params: month ? { month } : undefined,
  })
  return data
}

export function useShopOverview(id: Uuid, month?: string) {
  return useQuery({
    queryKey: ['admin', 'shop-overview', id, month ?? ''],
    queryFn: () => getShopOverview(id, month),
    staleTime: 30_000,
  })
}

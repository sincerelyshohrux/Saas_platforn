import type { Money, Quantity, Uuid } from '@/shared/api/types'
import type { Unit } from '@/shared/utils/quantity'

export interface AnalyticsSummary {
  month: string
  date_from: string
  date_to: string
  orders_count: number
  items_sold: Quantity
  revenue: Money
  cost: Money
  profit: Money
  returns_value: Money
  average_order: Money
  prev_orders_count: number
  prev_revenue: Money
  prev_profit: Money
  orders_change_pct: number | null
  revenue_change_pct: number | null
  profit_change_pct: number | null
}

export interface DailyRow {
  date: string
  orders_count: number
  revenue: Money
  profit: Money
}

export interface MonthlyRow {
  month: string
  orders_count: number
  revenue: Money
  profit: Money
}

export interface TopProduct {
  product_id: Uuid
  code: string
  name: string
  unit: Unit
  quantity: Quantity
  bonus_quantity: Quantity
  revenue: Money
  profit: Money
}

export interface TopCustomer {
  customer_id: Uuid
  name: string
  phone: string
  balance: Money
  orders_count: number
  revenue: Money
  profit: Money
}

export interface SourceRow {
  source: 'admin' | 'agent' | 'telegram'
  orders_count: number
  total: Money
}

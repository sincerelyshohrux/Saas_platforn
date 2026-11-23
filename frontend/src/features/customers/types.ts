import type { Region } from '@/features/admin/types'
import type { IsoDate, IsoDateTime, Money, Uuid } from '@/shared/api/types'

export interface Customer {
  id: Uuid
  name: string
  phone: string
  address: string
  region: Region | ''
  latitude: string | null
  longitude: string | null
  location_accuracy: number | null
  telegram_username: string
  /** The customer opened a Telegram invite and uses the Mini App. */
  telegram_linked: boolean
  /** Absent for agents. Signed: > 0 debt, < 0 advance. */
  balance?: Money
  /** Absent for agents. Highest debt allowed; null = no limit. */
  credit_limit?: Money | null
  /** Absent for agents. When the current debt should be paid (YYYY-MM-DD). */
  debt_due_date?: IsoDate | null
  last_order_at: IsoDateTime | null
  /** Absent for agents. */
  note?: string
  is_active: boolean
  has_location: boolean
  created_at: IsoDateTime
}

export type CustomerTab = 'all' | 'debt' | 'advance'
export type CustomerOrdering = 'name' | '-name' | 'balance' | '-balance' | 'last_order_at' | '-last_order_at'

export interface CustomerListParams {
  page: number
  page_size: number
  search?: string
  has_debt?: 'true'
  has_advance?: 'true'
  is_active?: 'true' | 'false'
  region?: Region
  ordering?: CustomerOrdering
}

export interface CustomerInput {
  name: string
  phone?: string
  address?: string
  region?: Region | ''
  latitude?: string | null
  longitude?: string | null
  location_accuracy?: number | null
  telegram_username?: string
  note?: string
  is_active?: boolean
  credit_limit?: string | null
  debt_due_date?: IsoDate | null
}

export interface CustomerSummary {
  orders_count: number
  revenue: Money
  profit: Money
  balance: Money
  total_debited: Money
  total_paid: Money
  last_payment_at: IsoDateTime | null
  last_order_at: IsoDateTime | null
  monthly: Array<{ month: string; revenue: Money; profit: Money }>
}

export type DebtKind =
  'SALE' | 'PAYMENT' | 'SALE_REVERSAL' | 'RETURN' | 'MANUAL_DEBT' | 'MANUAL_PAYMENT' | 'REFUND'

export interface DebtEntry {
  id: Uuid
  kind: DebtKind
  amount: Money
  balance_after: Money
  note: string
  created_by_name: string | null
  created_at: IsoDateTime
}

export type ManualEntryType = 'debt' | 'payment' | 'refund'

export interface Debtor {
  customer_id: Uuid
  customer_name: string
  phone: string
  region: Region | ''
  balance: Money
  credit_limit: Money | null
  debt_due_date: IsoDate | null
  telegram_linked: boolean
  last_payment_at: IsoDateTime | null
  last_order_at: IsoDateTime | null
}

export interface DebtStats {
  total_debt: Money
  debtors_count: number
  total_advance: Money
  advances_count: number
  overdue_debt: Money
  overdue_count: number
}

export interface CustomerPin {
  id: Uuid
  name: string
  phone: string
  latitude: string
  longitude: string
  balance: Money
}

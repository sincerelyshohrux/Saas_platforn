import type { IsoDateTime, Money, Quantity, Uuid } from '@/shared/api/types'
import type { Unit } from '@/shared/utils/quantity'

export type OrderStatus = 'new' | 'confirmed' | 'in_delivery' | 'delivered' | 'cancelled'
export type OrderSource = 'admin' | 'agent' | 'telegram'
export const ORDER_STATUSES: readonly OrderStatus[] = [
  'new',
  'confirmed',
  'in_delivery',
  'delivered',
  'cancelled',
]

export interface OrderListItem {
  id: Uuid
  number: number
  customer: { id: Uuid; name: string; phone: string }
  created_by: { id: Uuid; name: string }
  source: OrderSource
  status: OrderStatus
  total: Money
  paid_amount: Money
  debt_amount: Money
  created_at: IsoDateTime
}

export interface OrderItem {
  id: Uuid
  product_id: Uuid
  product_code: string
  product_name: string
  unit: Unit
  quantity: Quantity
  unit_price: Money
  line_total: Money
  is_bonus: boolean
  returned_quantity: Quantity
  charged_quantity: Quantity
}

export interface OrderDetail extends OrderListItem {
  comment: string
  previous_balance: Money
  new_balance: Money
  address: string
  confirmed_at: IsoDateTime | null
  delivered_at: IsoDateTime | null
  cancelled_at: IsoDateTime | null
  items: OrderItem[]
  bonus_summary: Array<{ product_id: Uuid; product_name: string; times: number; bonus_qty: Quantity }>
  returns: Array<{
    id: Uuid
    number: number
    total_value: Money
    charged_bonus_value: Money
    reason: string
    created_at: IsoDateTime
  }>
  /** Current balance; null for agents. */
  customer_balance: Money | null
}

export interface OrderListParams {
  page: number
  page_size: number
  status?: OrderStatus
  source?: OrderSource
  search?: string
  date_from?: string
  date_to?: string
  customer?: Uuid
}

export interface ItemInput {
  product_id: Uuid
  quantity: string
}

export interface OrderInput {
  customer_id: Uuid
  items: ItemInput[]
  paid_amount: Money
  comment: string
  /** Shop admin only: confirm an order that takes the customer over their credit limit. */
  allow_over_limit?: boolean
}

export interface PreviewLine {
  product_id: Uuid
  code: string
  name: string
  unit: Unit
  quantity: Quantity
  unit_price: Money
  line_total: Money
  bonus_qty: Quantity
  stock: Quantity
  shortage: Quantity
}

export interface OrderPreview {
  lines: PreviewLine[]
  total: Money
  customer_balance: Money | null
  /** Highest debt allowed for the chosen customer (null = no limit). */
  customer_credit_limit: Money | null
}

export interface ReturnPreview {
  lines: Array<{
    order_item_id: Uuid
    product_id: Uuid
    product_name: string
    unit: Unit
    quantity: Quantity
    unit_price: Money
    value: Money
  }>
  excess_bonus: Array<{
    product_id: Uuid
    product_name: string
    quantity: Quantity
    unit_price: Money
    charge_value: Money
  }>
  value: Money
}

export type ExcessMode = 'return' | 'charge'

export interface ReturnInput {
  items: Array<{ order_item_id: Uuid; quantity: string }>
  excess_bonus: Array<{ product_id: Uuid; mode: ExcessMode }>
  reason: string
}

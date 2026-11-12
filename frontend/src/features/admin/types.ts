import type { IsoDateTime, Money, Uuid } from '@/shared/api/types'

export const REGIONS = [
  'tashkent_city',
  'tashkent',
  'andijan',
  'bukhara',
  'fergana',
  'jizzakh',
  'khorezm',
  'namangan',
  'navoi',
  'kashkadarya',
  'karakalpakstan',
  'samarkand',
  'syrdarya',
  'surkhandarya',
] as const
export type Region = (typeof REGIONS)[number]

export type SubscriptionStatus = 'active' | 'expiring' | 'expired' | 'unlimited'
export type ExtendPeriod = '1m' | '3m' | '6m' | '1y' | 'unlimited'
export type PricedPeriod = Exclude<ExtendPeriod, 'unlimited'>
export type PaymentMethod = 'cash' | 'card' | 'transfer' | 'other'

export interface ShopAdmin {
  id: Uuid
  username: string
  full_name: string
  must_change_password: boolean
}

export interface Shop {
  id: Uuid
  name: string
  slug: string
  phone: string
  region: Region | ''
  region_display: string
  address: string
  latitude: string | null
  longitude: string | null
  is_active: boolean
  plan_expires_at: IsoDateTime | null
  subscription_status: SubscriptionStatus
  days_left: number | null
  admin: ShopAdmin | null
  created_at: IsoDateTime
}

export type ShopOrdering =
  | 'name'
  | '-name'
  | 'created_at'
  | '-created_at'
  | 'plan_expires_at'
  | '-plan_expires_at'
  | 'region'
  | '-region'

export interface ShopListParams {
  page: number
  page_size: number
  search?: string
  is_active?: 'true' | 'false'
  region?: Region
  subscription?: SubscriptionStatus
  ordering?: ShopOrdering
}

/** Fields shared by create and edit; empty strings are omitted before sending. */
export interface ShopFields {
  name: string
  phone?: string
  region?: Region | ''
  address?: string
  latitude?: string | null
  longitude?: string | null
}

export interface ShopCreateInput extends ShopFields {
  slug: string
  username: string
  full_name?: string
}

export interface ShopCreateResponse {
  shop: Shop
  temp_password: string
}

export interface ExtendSubscriptionInput {
  period: ExtendPeriod
  /** Omitted → the server uses the price list (with the multi-month discount). */
  amount?: Money
  method?: PaymentMethod
  note?: string
}

export interface PriceQuote {
  period: PricedPeriod
  months: number
  list_price: Money
  discount_percent: string
  discount_amount: Money
  price: Money
  monthly_effective: Money
}

export interface Pricing {
  monthly_price: Money
  discount_3m: string
  discount_6m: string
  discount_1y: string
  pay_card_number: string
  pay_card_holder: string
  pay_details: string
  quotes: PriceQuote[]
  updated_at: string
}

export type PricingInput = Pick<
  Pricing,
  | 'monthly_price'
  | 'discount_3m'
  | 'discount_6m'
  | 'discount_1y'
  | 'pay_card_number'
  | 'pay_card_holder'
  | 'pay_details'
>

export interface SubscriptionPaymentRow {
  id: Uuid
  plan: ExtendPeriod | 'trial' | 'gift'
  amount: Money
  list_amount: Money | null
  discount_percent: string | null
  gift_days: number | null
  period_start: string
  period_end: string | null
  paid_at: string
  method: PaymentMethod | ''
  note: string
}

export interface MySubscription {
  plan_expires_at: string | null
  status: SubscriptionStatus
  days_left: number | null
  quotes: PriceQuote[]
  payments: SubscriptionPaymentRow[]
}

export interface PlatformOverview {
  month: string
  shops_total: number
  shops_active: number
  shops_blocked: number
  shops_new_this_month: number
  shops_expired: number
  gmv: Money
  gmv_change_pct: number | null
  orders: number
  orders_change_pct: number | null
  subscription_revenue: Money
  daily: Array<{ date: string; gmv: Money }>
  top_shops: Array<{ shop_id: Uuid; shop_name: string; gmv: Money; orders: number }>
  monthly_new_shops: Array<{ month: string; count: number }>
}

export interface AuditEntry {
  id: Uuid
  created_at: string
  action: string
  object_type: string
  object_id: string
  old: Record<string, unknown> | null
  new: Record<string, unknown> | null
  ip: string | null
  user: { id: Uuid; name: string; role: string } | null
  shop: { id: Uuid; name: string } | null
}

export interface AuditParams {
  action?: string
  shop?: Uuid
  date_from?: string
  date_to?: string
}

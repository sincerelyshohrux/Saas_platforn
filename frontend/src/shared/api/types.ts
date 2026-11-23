/** Decimal string from the API, e.g. "12500.00". Never parse with Number()/parseFloat(). */
export type Money = string
/** Decimal quantity string, e.g. "2.500". */
export type Quantity = string
/** ISO 8601 UTC timestamp. */
export type IsoDateTime = string
/** Calendar date in the shop's time zone, "YYYY-MM-DD". */
export type IsoDate = string
export type Uuid = string

export type Role = 'SUPER_ADMIN' | 'SHOP_ADMIN' | 'AGENT' | 'DRIVER' | 'CUSTOMER'

export interface Paginated<T> {
  count: number
  next: string | null
  previous: string | null
  results: T[]
}

export interface CursorPage<T> {
  next: string | null
  previous: string | null
  results: T[]
}

export interface ApiErrorBody {
  code: string
  detail: string
  fields?: Record<string, string[]>
}

export interface HealthStatus {
  status: 'ok' | 'degraded'
  db: boolean
  cache: boolean
}

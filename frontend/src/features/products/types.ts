import type { IsoDateTime, Money, Quantity, Uuid } from '@/shared/api/types'
import type { Unit } from '@/shared/utils/quantity'

export interface Category {
  id: Uuid
  name: string
  products_count: number
  created_at: IsoDateTime
}

export interface CategoryRef {
  id: Uuid
  name: string
}

export interface Product {
  id: Uuid
  code: string
  name: string
  price: Money
  /** Absent for agents (profit data is admin-only). */
  cost_price?: Money
  unit: Unit
  stock: Quantity
  min_stock: Quantity
  is_low_stock: boolean
  image_url: string | null
  thumbnail_url: string | null
  category: CategoryRef | null
  /** kg per unit of sale (delivery planning). */
  weight_kg: string | null
  exclude_from_global_bonus: boolean
  is_active: boolean
  created_at: IsoDateTime
  updated_at: IsoDateTime
}

export type ProductOrdering =
  'code' | '-code' | 'name' | '-name' | 'price' | '-price' | 'stock' | '-stock' | 'created_at' | '-created_at'

export type StockFilter = 'in' | 'out' | 'low'

export interface ProductListParams {
  page: number
  page_size: number
  search?: string
  is_active?: 'true' | 'false'
  in_stock?: 'true' | 'false'
  low_stock?: 'true'
  /** A category id, or "none" for products without a category. */
  category?: string
  ordering?: ProductOrdering
}

export interface ProductInput {
  code: string
  name: string
  price: Money
  cost_price: Money
  unit: Unit
  min_stock: Quantity
  category_id: Uuid | null
  weight_kg: string | null
  exclude_from_global_bonus: boolean
  is_active?: boolean
}

export interface ProductSearchResult {
  id: Uuid
  code: string
  name: string
  unit: Unit
  stock: Quantity
  price: Money
}

export interface CatalogStats {
  active_count: number
  units_in_stock: Quantity
  stock_value_at_cost: Money
  out_of_stock_count: number
  low_stock_count: number
}

export type ImportStatus = 'pending' | 'processing' | 'done' | 'failed'

export interface ImportJob {
  job_id: Uuid
  status: ImportStatus
  original_name: string
  total: number
  created: number
  updated: number
  skipped: number
  preview_rows: Array<{ line: number; code: string; name: string; price: Money }>
  /** Rows that were NOT added, with the reason (first 500). */
  skipped_rows: Array<{ line: number; code: string; name: string; price: string; reason: string }>
  errors_url: string | null
  error_message: string
  created_at: IsoDateTime
  finished_at: IsoDateTime | null
}

export type MovementKind = 'IN' | 'SALE' | 'BONUS' | 'CANCEL' | 'RETURN' | 'ADJUST'

export interface StockMovement {
  id: Uuid
  product_id: Uuid
  product_code: string
  product_name: string
  unit: Unit
  kind: MovementKind
  quantity: Quantity
  balance_after: Quantity
  note: string
  created_by_name: string | null
  created_at: IsoDateTime
}

export interface StockMovementParams {
  product?: Uuid
  kind?: MovementKind
  date_from?: string
  date_to?: string
}

export interface StockResult {
  product_id: Uuid
  stock: Quantity
}

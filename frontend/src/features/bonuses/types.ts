import type { CategoryRef } from '@/features/products/types'
import type { IsoDateTime, Quantity, Uuid } from '@/shared/api/types'
import type { Unit } from '@/shared/utils/quantity'

export type BonusStatus = 'active' | 'inactive' | 'scheduled' | 'expired' | 'exhausted' | 'archived'

export interface BonusRuleProduct {
  id: Uuid
  code: string
  name: string
  unit: Unit
  is_active: boolean
}

export interface BonusRule {
  id: Uuid
  /** Both null = global rule (every product). */
  product: BonusRuleProduct | null
  category: CategoryRef | null
  buy_qty: Quantity
  bonus_qty: Quantity
  is_repeatable: boolean
  /** null = unlimited. */
  budget_total: Quantity | null
  budget_used: Quantity
  budget_remaining: Quantity | null
  starts_at: IsoDateTime | null
  ends_at: IsoDateTime | null
  is_active: boolean
  is_archived: boolean
  status: BonusStatus
  /** > 0 → product / buy / bonus / repeatable can no longer change. */
  applications_count: number
  created_at: IsoDateTime
}

export interface BonusRuleInput {
  product_id: Uuid | null
  category_id: Uuid | null
  buy_qty: string
  bonus_qty: string
  is_repeatable: boolean
  budget_total: string | null
  starts_at: IsoDateTime | null
  ends_at: IsoDateTime | null
  is_active: boolean
}

export interface BonusRuleListParams {
  page: number
  page_size: number
  archived: boolean
  search?: string
}

export interface SimulateResult {
  total_bonus: Quantity
  breakdown: Array<{ rule_id: Uuid; buy_qty: Quantity; times: number; bonus_qty: Quantity }>
}

export interface BonusReportRow {
  rule_id: Uuid
  product_id: Uuid | null
  product_name: string | null
  category_id: Uuid | null
  category_name: string | null
  buy_qty: Quantity
  bonus_qty: Quantity
  is_repeatable: boolean
  times_used: number
  bonus_given: Quantity
  budget_total: Quantity | null
  budget_used: Quantity
  budget_remaining: Quantity | null
  is_active: boolean
  is_archived: boolean
  status: BonusStatus
}

export interface TierInput {
  buy_qty: string
  bonus_qty: string
  is_repeatable: boolean
}

export type BulkTarget = 'products' | 'category' | 'all'

export interface BulkRulesInput {
  target: BulkTarget
  product_ids: Uuid[]
  category_id: Uuid | null
  tiers: TierInput[]
  budget_total: string | null
  starts_at: IsoDateTime | null
  ends_at: IsoDateTime | null
  is_active: boolean
  replace_existing: boolean
}

export interface BulkResult {
  created: number
  replaced: number
  skipped: Array<{ product_id: Uuid | null; code: string; buy_qty: Quantity; reason: string }>
}

export interface RuleImportResult extends BulkResult {
  total: number
  errors: Array<{ line: number; code: string; reason: string }>
}

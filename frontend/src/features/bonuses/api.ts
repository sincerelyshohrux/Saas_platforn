import { cleanParams } from '@/features/admin/api'
import { api } from '@/shared/api/client'
import type { Paginated, Uuid } from '@/shared/api/types'

import type {
  BonusReportRow,
  BonusRule,
  BonusRuleInput,
  BonusRuleListParams,
  BulkResult,
  BulkRulesInput,
  RuleImportResult,
  SimulateResult,
} from './types'

export async function listBonusRules(params: BonusRuleListParams): Promise<Paginated<BonusRule>> {
  const { data } = await api.get<Paginated<BonusRule>>('/bonuses/rules/', { params: cleanParams(params) })
  return data
}

export async function createBonusRule(input: BonusRuleInput): Promise<BonusRule> {
  const { data } = await api.post<BonusRule>('/bonuses/rules/', input)
  return data
}

export async function updateBonusRule(id: Uuid, input: Partial<BonusRuleInput>): Promise<BonusRule> {
  const { data } = await api.patch<BonusRule>(`/bonuses/rules/${id}/`, input)
  return data
}

export async function archiveBonusRule(id: Uuid): Promise<BonusRule> {
  const { data } = await api.delete<BonusRule>(`/bonuses/rules/${id}/`)
  return data
}

export async function simulateBonus(input: {
  product_id: Uuid | null
  quantity: string
}): Promise<SimulateResult> {
  const { data } = await api.post<SimulateResult>('/bonuses/simulate/', input)
  return data
}

export async function getBonusReport(params: {
  date_from?: string
  date_to?: string
}): Promise<BonusReportRow[]> {
  const { data } = await api.get<BonusReportRow[]>('/bonuses/report/', { params: cleanParams(params) })
  return data
}

export async function bulkCreateRules(input: BulkRulesInput): Promise<BulkResult> {
  const { data } = await api.post<BulkResult>('/bonuses/rules/bulk/', input)
  return data
}

export async function importRules(file: File): Promise<RuleImportResult> {
  const form = new FormData()
  form.append('file', file)
  const { data } = await api.post<RuleImportResult>('/bonuses/rules/import/', form)
  return data
}

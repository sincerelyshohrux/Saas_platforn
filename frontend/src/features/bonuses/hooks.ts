import { keepPreviousData, useMutation, useQuery, useQueryClient } from '@tanstack/react-query'

import type { Uuid } from '@/shared/api/types'

import {
  archiveBonusRule,
  bulkCreateRules,
  createBonusRule,
  importRules,
  getBonusReport,
  listBonusRules,
  simulateBonus,
  updateBonusRule,
} from './api'
import type { BonusRuleInput, BonusRuleListParams } from './types'

export const bonusKeys = {
  all: ['bonuses'] as const,
  rules: (params: BonusRuleListParams) => [...bonusKeys.all, 'rules', params] as const,
  report: (params: { date_from?: string; date_to?: string }) => [...bonusKeys.all, 'report', params] as const,
  simulate: (productId: Uuid | null, quantity: string) =>
    [...bonusKeys.all, 'simulate', productId, quantity] as const,
}

export function useBonusRules(params: BonusRuleListParams) {
  return useQuery({
    queryKey: bonusKeys.rules(params),
    queryFn: () => listBonusRules(params),
    placeholderData: keepPreviousData,
  })
}

export function useBonusReport(params: { date_from?: string; date_to?: string }) {
  return useQuery({
    queryKey: bonusKeys.report(params),
    queryFn: () => getBonusReport(params),
    placeholderData: keepPreviousData,
  })
}

/** Simulation has no side effects, so it is a query keyed by its input (null quantity = disabled). */
export function useBonusSimulation(productId: Uuid | null, quantity: string | null) {
  return useQuery({
    queryKey: bonusKeys.simulate(productId, quantity ?? ''),
    queryFn: () => simulateBonus({ product_id: productId, quantity: quantity ?? '' }),
    enabled: quantity !== null,
    placeholderData: keepPreviousData,
  })
}

function useInvalidateBonuses() {
  const queryClient = useQueryClient()
  return () => queryClient.invalidateQueries({ queryKey: bonusKeys.all })
}

export function useSaveBonusRule() {
  const invalidate = useInvalidateBonuses()
  return useMutation({
    mutationFn: ({ id, input }: { id: Uuid | null; input: BonusRuleInput }) =>
      id ? updateBonusRule(id, input) : createBonusRule(input),
    onSuccess: invalidate,
  })
}

export function useToggleBonusRule() {
  const invalidate = useInvalidateBonuses()
  return useMutation({
    mutationFn: ({ id, is_active }: { id: Uuid; is_active: boolean }) => updateBonusRule(id, { is_active }),
    onSuccess: invalidate,
  })
}

export function useArchiveBonusRule() {
  const invalidate = useInvalidateBonuses()
  return useMutation({ mutationFn: archiveBonusRule, onSuccess: invalidate })
}

export function useBulkCreateRules() {
  const invalidate = useInvalidateBonuses()
  return useMutation({ mutationFn: bulkCreateRules, onSuccess: invalidate })
}

export function useImportRules() {
  const invalidate = useInvalidateBonuses()
  return useMutation({ mutationFn: importRules, onSuccess: invalidate })
}

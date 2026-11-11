import { keepPreviousData, useQuery } from '@tanstack/react-query'

import { getDaily, getMonthly, getSources, getSummary, getTopCustomers, getTopProducts } from './api'

/** Stats are recomputed in the background: refresh at most every minute. */
const FRESH = { staleTime: 60_000, placeholderData: keepPreviousData } as const

export const analyticsKeys = { all: ['analytics'] as const }

export function useSummary(month?: string) {
  return useQuery({
    queryKey: [...analyticsKeys.all, 'summary', month],
    queryFn: () => getSummary(month),
    ...FRESH,
  })
}

export function useDaily(dateFrom: string, dateTo: string) {
  return useQuery({
    queryKey: [...analyticsKeys.all, 'daily', dateFrom, dateTo],
    queryFn: () => getDaily(dateFrom, dateTo),
    ...FRESH,
  })
}

export function useMonthly(months = 12) {
  return useQuery({
    queryKey: [...analyticsKeys.all, 'monthly', months],
    queryFn: () => getMonthly(months),
    ...FRESH,
  })
}

export function useTopProducts(month?: string, limit = 10) {
  return useQuery({
    queryKey: [...analyticsKeys.all, 'top-products', month, limit],
    queryFn: () => getTopProducts(month, limit),
    ...FRESH,
  })
}

export function useTopCustomers(month?: string, limit = 10) {
  return useQuery({
    queryKey: [...analyticsKeys.all, 'top-customers', month, limit],
    queryFn: () => getTopCustomers(month, limit),
    ...FRESH,
  })
}

export function useSources(month?: string) {
  return useQuery({
    queryKey: [...analyticsKeys.all, 'sources', month],
    queryFn: () => getSources(month),
    ...FRESH,
  })
}

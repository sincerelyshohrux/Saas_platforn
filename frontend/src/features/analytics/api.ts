import { cleanParams } from '@/features/admin/api'
import { api } from '@/shared/api/client'

import type { AnalyticsSummary, DailyRow, MonthlyRow, SourceRow, TopCustomer, TopProduct } from './types'

export async function getSummary(month?: string): Promise<AnalyticsSummary> {
  const { data } = await api.get<AnalyticsSummary>('/analytics/summary/', { params: cleanParams({ month }) })
  return data
}

export async function getDaily(dateFrom: string, dateTo: string): Promise<DailyRow[]> {
  const { data } = await api.get<DailyRow[]>('/analytics/daily/', {
    params: { date_from: dateFrom, date_to: dateTo },
  })
  return data
}

export async function getMonthly(months = 12): Promise<MonthlyRow[]> {
  const { data } = await api.get<MonthlyRow[]>('/analytics/monthly/', { params: { months } })
  return data
}

export async function getTopProducts(month?: string, limit = 10): Promise<TopProduct[]> {
  const { data } = await api.get<TopProduct[]>('/analytics/top-products/', {
    params: cleanParams({ month, limit }),
  })
  return data
}

export async function getTopCustomers(month?: string, limit = 10): Promise<TopCustomer[]> {
  const { data } = await api.get<TopCustomer[]>('/analytics/customers-top/', {
    params: cleanParams({ month, limit }),
  })
  return data
}

export async function getSources(month?: string): Promise<SourceRow[]> {
  const { data } = await api.get<SourceRow[]>('/analytics/sources/', { params: cleanParams({ month }) })
  return data
}

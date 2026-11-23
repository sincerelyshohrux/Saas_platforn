import { cleanParams } from '@/features/admin/api'
import { api } from '@/shared/api/client'
import type { CursorPage, Paginated, Uuid } from '@/shared/api/types'

import type {
  Customer,
  CustomerInput,
  CustomerListParams,
  CustomerPin,
  CustomerSummary,
  DebtEntry,
  Debtor,
  DebtStats,
  ManualEntryType,
} from './types'

export async function listCustomers(params: CustomerListParams): Promise<Paginated<Customer>> {
  const { data } = await api.get<Paginated<Customer>>('/customers/', { params: cleanParams(params) })
  return data
}

export async function findCustomersByPhone(phone: string): Promise<Customer[]> {
  const { data } = await api.get<Paginated<Customer>>('/customers/', { params: { phone, page_size: 5 } })
  return data.results
}

export async function getCustomer(id: Uuid): Promise<Customer> {
  const { data } = await api.get<Customer>(`/customers/${id}/`)
  return data
}

export async function createCustomer(input: CustomerInput): Promise<Customer> {
  const { data } = await api.post<Customer>('/customers/', input)
  return data
}

export async function updateCustomer(id: Uuid, input: Partial<CustomerInput>): Promise<Customer> {
  const { data } = await api.patch<Customer>(`/customers/${id}/`, input)
  return data
}

export async function getCustomerSummary(id: Uuid): Promise<CustomerSummary> {
  const { data } = await api.get<CustomerSummary>(`/customers/${id}/summary/`)
  return data
}

export async function listDebtEntries(id: Uuid, cursor: string | null): Promise<CursorPage<DebtEntry>> {
  const { data } = await api.get<CursorPage<DebtEntry>>(`/customers/${id}/debt-entries/`, {
    params: cleanParams({ cursor: cursor ?? undefined }),
  })
  return data
}

export async function listCustomerPins(): Promise<CustomerPin[]> {
  const { data } = await api.get<CustomerPin[]>('/map/customers/')
  return data
}

export async function listDebtors(
  kind: 'debt' | 'advance',
  params: { page: number; page_size: number; search?: string; overdue?: 'true' },
): Promise<Paginated<Debtor>> {
  const url = kind === 'debt' ? '/debts/' : '/debts/advances/'
  const { data } = await api.get<Paginated<Debtor>>(url, { params: cleanParams(params) })
  return data
}

export async function getDebtStats(): Promise<DebtStats> {
  const { data } = await api.get<DebtStats>('/debts/stats/')
  return data
}

export async function createDebtEntry(
  input: { customer_id: Uuid; type: ManualEntryType; amount: string; note?: string },
  idempotencyKey: string,
): Promise<{ customer_id: Uuid; balance: string; entry_id: Uuid }> {
  const { data } = await api.post('/debts/entries/', cleanParams(input), {
    headers: { 'Idempotency-Key': idempotencyKey },
  })
  return data as { customer_id: Uuid; balance: string; entry_id: Uuid }
}

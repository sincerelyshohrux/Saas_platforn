import {
  keepPreviousData,
  useInfiniteQuery,
  useMutation,
  useQuery,
  useQueryClient,
} from '@tanstack/react-query'

import { cursorFrom } from '@/features/products/api'
import type { Uuid } from '@/shared/api/types'

import {
  createCustomer,
  createDebtEntry,
  getCustomer,
  getCustomerSummary,
  getDebtStats,
  listCustomerPins,
  listCustomers,
  listDebtEntries,
  listDebtors,
  updateCustomer,
} from './api'
import type { CustomerInput, CustomerListParams, ManualEntryType } from './types'

export const customerKeys = {
  all: ['customers'] as const,
  list: (params: CustomerListParams) => [...customerKeys.all, 'list', params] as const,
  detail: (id: Uuid) => [...customerKeys.all, 'detail', id] as const,
  summary: (id: Uuid) => [...customerKeys.all, 'summary', id] as const,
  ledger: (id: Uuid) => [...customerKeys.all, 'ledger', id] as const,
  pins: () => [...customerKeys.all, 'pins'] as const,
  debts: ['debts'] as const,
}

/** Customer data and balances move together: refresh both families after any write. */
function useInvalidateCustomers() {
  const queryClient = useQueryClient()
  return () =>
    Promise.all([
      queryClient.invalidateQueries({ queryKey: customerKeys.all }),
      queryClient.invalidateQueries({ queryKey: customerKeys.debts }),
    ])
}

export function useCustomers(params: CustomerListParams) {
  return useQuery({
    queryKey: customerKeys.list(params),
    queryFn: () => listCustomers(params),
    placeholderData: keepPreviousData,
  })
}

export function useCustomer(id: Uuid) {
  return useQuery({ queryKey: customerKeys.detail(id), queryFn: () => getCustomer(id) })
}

export function useCustomerSummary(id: Uuid, enabled: boolean) {
  return useQuery({ queryKey: customerKeys.summary(id), queryFn: () => getCustomerSummary(id), enabled })
}

export function useDebtEntries(id: Uuid, enabled: boolean) {
  return useInfiniteQuery({
    queryKey: customerKeys.ledger(id),
    queryFn: ({ pageParam }) => listDebtEntries(id, pageParam),
    initialPageParam: null as string | null,
    getNextPageParam: (page) => cursorFrom(page.next),
    enabled,
  })
}

export function useCustomerPins(enabled: boolean) {
  return useQuery({ queryKey: customerKeys.pins(), queryFn: listCustomerPins, enabled })
}

export function useDebtors(
  kind: 'debt' | 'advance',
  params: { page: number; page_size: number; search?: string; overdue?: 'true' },
) {
  return useQuery({
    queryKey: [...customerKeys.debts, kind, params],
    queryFn: () => listDebtors(kind, params),
    placeholderData: keepPreviousData,
  })
}

export function useDebtStats(enabled = true) {
  return useQuery({ queryKey: [...customerKeys.debts, 'stats'], queryFn: getDebtStats, enabled })
}

export function useCreateCustomer() {
  const invalidate = useInvalidateCustomers()
  return useMutation({ mutationFn: (input: CustomerInput) => createCustomer(input), onSuccess: invalidate })
}

export function useUpdateCustomer() {
  const invalidate = useInvalidateCustomers()
  return useMutation({
    mutationFn: ({ id, input }: { id: Uuid; input: Partial<CustomerInput> }) => updateCustomer(id, input),
    onSuccess: invalidate,
  })
}

export function useCreateDebtEntry() {
  const invalidate = useInvalidateCustomers()
  return useMutation({
    mutationFn: ({
      input,
      key,
    }: {
      input: { customer_id: Uuid; type: ManualEntryType; amount: string; note?: string }
      key: string
    }) => createDebtEntry(input, key),
    onSuccess: invalidate,
  })
}

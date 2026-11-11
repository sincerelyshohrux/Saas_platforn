import { keepPreviousData, useMutation, useQuery, useQueryClient } from '@tanstack/react-query'

import type { Uuid } from '@/shared/api/types'

import {
  createOrder,
  createReturn,
  editOrder,
  getOrder,
  listCustomerOrders,
  listOrders,
  previewOrder,
  previewReturn,
  setOrderStatus,
} from './api'
import type { ItemInput, OrderInput, OrderListParams, OrderStatus, ReturnInput } from './types'

export const orderKeys = {
  all: ['orders'] as const,
  list: (params: OrderListParams) => [...orderKeys.all, 'list', params] as const,
  detail: (id: Uuid) => [...orderKeys.all, 'detail', id] as const,
  preview: (customerId: Uuid | null, items: ItemInput[]) =>
    [...orderKeys.all, 'preview', customerId, items] as const,
  customer: (customerId: Uuid, page: number) => [...orderKeys.all, 'customer', customerId, page] as const,
}

/** An order changes stock, balances, bonus budgets and the dashboard: refresh all of them. */
function useInvalidateAfterOrder() {
  const queryClient = useQueryClient()
  return () =>
    Promise.all(
      [orderKeys.all, ['products'], ['stock'], ['customers'], ['debts'], ['bonuses'], ['analytics']].map(
        (queryKey) => queryClient.invalidateQueries({ queryKey }),
      ),
    )
}

export function useOrders(params: OrderListParams, enabled = true) {
  return useQuery({
    queryKey: orderKeys.list(params),
    queryFn: () => listOrders(params),
    placeholderData: keepPreviousData,
    enabled,
  })
}

export function useOrder(id: Uuid | null) {
  return useQuery({
    queryKey: orderKeys.detail(id ?? ''),
    queryFn: () => getOrder(id as Uuid),
    enabled: id !== null,
  })
}

export function useOrderPreview(customerId: Uuid | null, items: ItemInput[]) {
  return useQuery({
    queryKey: orderKeys.preview(customerId, items),
    queryFn: () => previewOrder({ customer_id: customerId ?? undefined, items }),
    enabled: items.length > 0,
    placeholderData: keepPreviousData,
    retry: false,
  })
}

export function useCustomerOrders(customerId: Uuid, page: number, enabled: boolean) {
  return useQuery({
    queryKey: orderKeys.customer(customerId, page),
    queryFn: () => listCustomerOrders(customerId, page),
    enabled,
    placeholderData: keepPreviousData,
  })
}

export function useCreateOrder() {
  const invalidate = useInvalidateAfterOrder()
  return useMutation({
    mutationFn: ({ input, key }: { input: OrderInput; key: string }) => createOrder(input, key),
    onSuccess: invalidate,
  })
}

export function useEditOrder() {
  const invalidate = useInvalidateAfterOrder()
  return useMutation({
    mutationFn: ({ id, input }: { id: Uuid; input: Partial<Omit<OrderInput, 'customer_id'>> }) =>
      editOrder(id, input),
    onSuccess: invalidate,
  })
}

export function useOrderStatus() {
  const invalidate = useInvalidateAfterOrder()
  return useMutation({
    mutationFn: ({ id, status }: { id: Uuid; status: OrderStatus }) => setOrderStatus(id, status),
    onSuccess: invalidate,
  })
}

export function useReturnPreview(id: Uuid, items: ReturnInput['items']) {
  return useQuery({
    queryKey: [...orderKeys.detail(id), 'return-preview', items],
    queryFn: () => previewReturn(id, items),
    enabled: items.length > 0,
    retry: false,
    placeholderData: keepPreviousData,
  })
}

export function useCreateReturn() {
  const invalidate = useInvalidateAfterOrder()
  return useMutation({
    mutationFn: ({ id, input, key }: { id: Uuid; input: ReturnInput; key: string }) =>
      createReturn(id, input, key),
    onSuccess: invalidate,
  })
}

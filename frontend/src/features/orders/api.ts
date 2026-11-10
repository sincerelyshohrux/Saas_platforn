import { cleanParams } from '@/features/admin/api'
import { api } from '@/shared/api/client'
import type { Paginated, Uuid } from '@/shared/api/types'

import type {
  ItemInput,
  OrderDetail,
  OrderInput,
  OrderListItem,
  OrderListParams,
  OrderPreview,
  OrderStatus,
  ReturnInput,
  ReturnPreview,
} from './types'

export async function listOrders(params: OrderListParams): Promise<Paginated<OrderListItem>> {
  const { data } = await api.get<Paginated<OrderListItem>>('/orders/', { params: cleanParams(params) })
  return data
}

export async function getOrder(id: Uuid): Promise<OrderDetail> {
  const { data } = await api.get<OrderDetail>(`/orders/${id}/`)
  return data
}

export async function previewOrder(input: { customer_id?: Uuid; items: ItemInput[] }): Promise<OrderPreview> {
  const { data } = await api.post<OrderPreview>('/orders/preview/', cleanParams(input))
  return data
}

export async function createOrder(input: OrderInput, idempotencyKey: string): Promise<OrderDetail> {
  const { data } = await api.post<OrderDetail>('/orders/', input, {
    headers: { 'Idempotency-Key': idempotencyKey },
  })
  return data
}

export async function editOrder(
  id: Uuid,
  input: Partial<Omit<OrderInput, 'customer_id'>>,
): Promise<OrderDetail> {
  const { data } = await api.patch<OrderDetail>(`/orders/${id}/`, input)
  return data
}

export async function setOrderStatus(id: Uuid, status: OrderStatus): Promise<OrderDetail> {
  const { data } = await api.patch<OrderDetail>(`/orders/${id}/status/`, { status })
  return data
}

export async function previewReturn(id: Uuid, items: ReturnInput['items']): Promise<ReturnPreview> {
  const { data } = await api.post<ReturnPreview>(`/orders/${id}/returns/preview/`, { items })
  return data
}

export async function createReturn(id: Uuid, input: ReturnInput, idempotencyKey: string): Promise<void> {
  await api.post(`/orders/${id}/returns/`, input, { headers: { 'Idempotency-Key': idempotencyKey } })
}

export async function getReceipt(id: Uuid): Promise<Blob> {
  const { data } = await api.get<Blob>(`/orders/${id}/receipt/`, { responseType: 'blob' })
  return data
}

export async function listCustomerOrders(customerId: Uuid, page: number): Promise<Paginated<OrderListItem>> {
  const { data } = await api.get<Paginated<OrderListItem>>(`/customers/${customerId}/orders/`, {
    params: { page, page_size: 10 },
  })
  return data
}

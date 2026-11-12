import { api } from '@/shared/api/client'
import type { IsoDateTime, Money, Paginated, Uuid } from '@/shared/api/types'

export type PayPeriod = '1m' | '3m' | '6m' | '1y'
export type RequestStatus = 'pending' | 'submitted' | 'approved' | 'rejected' | 'cancelled'

export interface PaymentDetails {
  pay_card_number: string
  pay_card_holder: string
  pay_details: string
}

export interface PaymentRequest {
  id: Uuid
  reference: string
  period: PayPeriod
  amount: Money
  list_amount: Money
  discount_percent: string
  provider: 'manual'
  status: RequestStatus
  has_receipt: boolean
  receipt_type: string
  payer_note: string
  submitted_at: IsoDateTime | null
  reviewed_at: IsoDateTime | null
  reject_reason: string
  period_end: IsoDateTime | null
  created_at: IsoDateTime
}

export interface AdminPaymentRequest extends PaymentRequest {
  shop: { id: Uuid; name: string; slug: string; plan_expires_at: IsoDateTime | null }
  reviewed_by_name: string
}

export interface BillingState {
  enabled: boolean
  details: PaymentDetails | null
  open: PaymentRequest | null
  history: PaymentRequest[]
}

export const billingKeys = {
  state: ['billing', 'state'] as const,
  queue: (status: string, page: number) => ['billing', 'queue', status, page] as const,
  all: ['billing'] as const,
}

export async function getBilling(): Promise<BillingState> {
  const { data } = await api.get<BillingState>('/shop/billing/')
  return data
}

export async function createPaymentRequest(period: PayPeriod): Promise<PaymentRequest> {
  const { data } = await api.post<PaymentRequest>('/shop/billing/requests/', { period })
  return data
}

export async function uploadReceipt(id: Uuid, file: File, note: string): Promise<PaymentRequest> {
  const form = new FormData()
  form.append('file', file)
  form.append('note', note)
  const { data } = await api.post<PaymentRequest>(`/shop/billing/requests/${id}/receipt/`, form)
  return data
}

export async function cancelPaymentRequest(id: Uuid): Promise<PaymentRequest> {
  const { data } = await api.post<PaymentRequest>(`/shop/billing/requests/${id}/cancel/`)
  return data
}

export async function listPaymentRequests(
  status: 'submitted' | 'all',
  page: number,
): Promise<Paginated<AdminPaymentRequest>> {
  const { data } = await api.get<Paginated<AdminPaymentRequest>>('/admin/payment-requests/', {
    params: { status, page },
  })
  return data
}

export async function getReceiptBlob(id: Uuid): Promise<Blob> {
  const { data } = await api.get<Blob>(`/admin/payment-requests/${id}/file/`, { responseType: 'blob' })
  return data
}

export async function approvePaymentRequest(id: Uuid): Promise<AdminPaymentRequest> {
  const { data } = await api.post<AdminPaymentRequest>(`/admin/payment-requests/${id}/approve/`)
  return data
}

export async function rejectPaymentRequest(id: Uuid, reason: string): Promise<AdminPaymentRequest> {
  const { data } = await api.post<AdminPaymentRequest>(`/admin/payment-requests/${id}/reject/`, { reason })
  return data
}

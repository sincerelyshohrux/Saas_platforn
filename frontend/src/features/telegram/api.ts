import { api } from '@/shared/api/client'
import type { IsoDateTime, Uuid } from '@/shared/api/types'

export interface TelegramStatus {
  linked: boolean
  configured: boolean
  bot_username: string
}

export interface TelegramLink {
  url: string
  expires_at: IsoDateTime
}

export interface CustomerInvite extends TelegramLink {
  /** Inline SVG document of the QR code for `url`. */
  qr_svg: string
}

export const telegramKeys = {
  status: ['telegram', 'status'] as const,
}

export async function getTelegramStatus(): Promise<TelegramStatus> {
  const { data } = await api.get<TelegramStatus>('/telegram/link/')
  return data
}

export async function createTelegramLink(): Promise<TelegramLink> {
  const { data } = await api.post<TelegramLink>('/telegram/link/')
  return data
}

export async function unlinkTelegram(): Promise<void> {
  await api.delete('/telegram/link/')
}

export async function createCustomerInvite(customerId: Uuid): Promise<CustomerInvite> {
  const { data } = await api.post<CustomerInvite>(`/customers/${customerId}/telegram-invite/`)
  return data
}

export async function unlinkCustomerTelegram(customerId: Uuid): Promise<void> {
  await api.delete(`/customers/${customerId}/telegram/`)
}

/** Telegram's own share sheet: the user picks a chat to forward the invite to. */
export function telegramShareUrl(url: string, text: string): string {
  return `https://t.me/share/url?url=${encodeURIComponent(url)}&text=${encodeURIComponent(text)}`
}

export function svgDataUri(svg: string): string {
  return `data:image/svg+xml;charset=utf-8,${encodeURIComponent(svg)}`
}

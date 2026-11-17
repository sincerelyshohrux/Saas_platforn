import axios, { type AxiosError, type InternalAxiosRequestConfig } from 'axios'

import type { IsoDateTime, Money, Paginated, Uuid } from '@/shared/api/types'
import i18n, { loadLanguage } from '@/shared/i18n'
import { isLanguage } from '@/shared/i18n/language'
import type { Unit } from '@/shared/utils/quantity'

import { shopSlug, webApp } from './telegram'

export interface TmaShop {
  name: string
  slug: string
  phone: string
}

export interface TmaCustomer {
  id: Uuid
  name: string
  phone: string
  address: string
  /** Signed: > 0 debt, < 0 advance. */
  balance: Money
  latitude: string | null
  longitude: string | null
}

export interface TmaSession {
  shop: TmaShop
  customer: TmaCustomer
}

export interface TmaCategory {
  id: Uuid
  name: string
}

export interface TmaProduct {
  id: Uuid
  code: string
  name: string
  price: Money
  unit: Unit
  in_stock: boolean
  image_url: string | null
  thumbnail_url: string | null
  category_id: Uuid | null
}

export type TmaOrderStatus = 'new' | 'confirmed' | 'in_delivery' | 'delivered' | 'cancelled'

export interface TmaOrder {
  id: Uuid
  number: number
  status: TmaOrderStatus
  source: string
  total: Money
  paid_amount: Money
  debt_amount: Money
  address: string
  comment: string
  created_at: IsoDateTime
  delivered_at: IsoDateTime | null
  items_count: number
}

export interface TmaOrderDetail extends TmaOrder {
  items: Array<{
    product_name: string
    unit: Unit
    quantity: string
    unit_price: Money
    line_total: Money
    is_bonus: boolean
    returned_quantity: string
  }>
  latitude: string | null
  longitude: string | null
}

export interface TmaPreview {
  lines: Array<{
    product_id: Uuid
    code: string
    name: string
    unit: Unit
    quantity: string
    unit_price: Money
    line_total: Money
    bonus_qty: string
    /** The shop may not have enough of this product right now. */
    short: boolean
  }>
  total: Money
  customer_balance: Money | null
}

export interface CartLine {
  product_id: Uuid
  quantity: string
}

export interface OrderInput {
  items: CartLine[]
  latitude: string
  longitude: string
  accuracy?: number | null
  address?: string
  comment?: string
}

// Tokens live in memory only: the Mini App re-authenticates from initData on every open.
let tokens: { access: string; refresh: string } | null = null

export const tmaApi = axios.create({
  baseURL: import.meta.env.VITE_API_URL ?? '/api/v1',
  headers: { 'X-Requested-With': 'XMLHttpRequest' },
  timeout: 30_000,
})
const bare = axios.create({ baseURL: tmaApi.defaults.baseURL, timeout: 30_000 })

export async function authenticate(): Promise<TmaSession> {
  const app = webApp()
  const { data } = await bare.post<TmaSession & { access: string; refresh: string; language: string | null }>(
    '/tma/auth/',
    { init_data: app?.initData ?? '', shop: shopSlug() },
    { headers: { 'Accept-Language': i18n.language } },
  )
  tokens = { access: data.access, refresh: data.refresh }
  // A language picked in the bot (/lang) wins over the Telegram app language.
  const language = data.language ?? undefined
  if (isLanguage(language) && language !== i18n.language) {
    await loadLanguage(language)
      .then(() => i18n.changeLanguage(language))
      .then(() => {
        document.documentElement.lang = i18n.language
      })
      .catch(() => undefined)
  }
  return { shop: data.shop, customer: data.customer }
}

let renewing: Promise<void> | null = null

/** Rotate the refresh token; if that fails (expired, blacklisted), sign in again from initData. */
function renew(): Promise<void> {
  renewing ??= (async () => {
    try {
      if (!tokens) throw new Error('no session')
      const { data } = await bare.post<{ access: string; refresh: string }>('/tma/refresh/', {
        refresh: tokens.refresh,
      })
      tokens = data
    } catch {
      await authenticate()
    }
  })().finally(() => {
    renewing = null
  })
  return renewing
}

tmaApi.interceptors.request.use((config) => {
  if (tokens) config.headers.set('Authorization', `Bearer ${tokens.access}`)
  config.headers.set('Accept-Language', i18n.language)
  return config
})

tmaApi.interceptors.response.use(
  (response) => response,
  async (error: AxiosError) => {
    const config = error.config as (InternalAxiosRequestConfig & { _retried?: boolean }) | undefined
    if (error.response?.status !== 401 || !config || config._retried) throw error
    config._retried = true
    await renew()
    config.headers.set('Authorization', `Bearer ${tokens?.access ?? ''}`)
    return tmaApi.request(config)
  },
)

export async function getMe(): Promise<TmaSession> {
  const { data } = await tmaApi.get<TmaSession>('/tma/me/')
  return data
}

export async function getCategories(): Promise<TmaCategory[]> {
  const { data } = await tmaApi.get<TmaCategory[]>('/tma/categories/')
  return data
}

export async function getProducts(params: {
  page: number
  search?: string
  category?: Uuid
}): Promise<Paginated<TmaProduct>> {
  const clean = Object.fromEntries(Object.entries({ ...params, page_size: 40 }).filter(([, v]) => v))
  const { data } = await tmaApi.get<Paginated<TmaProduct>>('/tma/products/', { params: clean })
  return data
}

export async function previewCart(items: CartLine[]): Promise<TmaPreview> {
  const { data } = await tmaApi.post<TmaPreview>('/tma/cart/preview/', { items })
  return data
}

export async function createOrder(input: OrderInput, idempotencyKey: string): Promise<TmaOrderDetail> {
  const { data } = await tmaApi.post<TmaOrderDetail>('/tma/orders/', input, {
    headers: { 'Idempotency-Key': idempotencyKey },
  })
  return data
}

export async function getOrders(page: number): Promise<Paginated<TmaOrder>> {
  const { data } = await tmaApi.get<Paginated<TmaOrder>>('/tma/orders/', { params: { page } })
  return data
}

export async function getOrder(id: Uuid): Promise<TmaOrderDetail> {
  const { data } = await tmaApi.get<TmaOrderDetail>(`/tma/orders/${id}/`)
  return data
}

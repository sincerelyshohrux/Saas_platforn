import { api } from '@/shared/api/client'
import type { Money, Uuid } from '@/shared/api/types'

export const QUICK_INTENTS = [
  'sales_summary',
  'orders_today',
  'top_debtors',
  'low_stock',
  'top_products',
  'agent_stats',
] as const
export type QuickIntent = (typeof QUICK_INTENTS)[number]

export interface AssistantState {
  configured: boolean
  intents: QuickIntent[]
}

export interface SalesSummary {
  month: string
  orders_count: number
  revenue: Money
  profit: Money
  average_order: Money
  returns_value: Money
  orders_change_pct: number | null
  revenue_change_pct: number | null
  profit_change_pct: number | null
}

export interface OrdersToday {
  date: string
  count: number
  total: Money
  paid: Money
  by_status: Record<string, number>
}

export interface Debtors {
  count: number
  total: Money
  items: { id: Uuid; name: string; phone: string; balance: Money }[]
}

export interface LowStock {
  count: number
  items: { id: Uuid; code: string; name: string; unit: string; stock: string; min_stock: string }[]
}

export interface TopProducts {
  month: string
  items: { product_id: Uuid; code: string; name: string; unit: string; quantity: string; revenue: Money }[]
}

export interface AgentStats {
  month: string
  items: { agent_id: Uuid; name: string; count: number; total: Money }[]
}

export interface CustomerBalances {
  query: string
  items: { id: Uuid; name: string; phone: string; balance: Money; is_active: boolean }[]
}

export type Answer =
  | { intent: 'sales_summary'; data: SalesSummary }
  | { intent: 'orders_today'; data: OrdersToday }
  | { intent: 'top_debtors'; data: Debtors }
  | { intent: 'low_stock'; data: LowStock }
  | { intent: 'top_products'; data: TopProducts }
  | { intent: 'agent_stats'; data: AgentStats }
  | { intent: 'customer_balance'; data: CustomerBalances }

export const assistantKeys = { state: ['assistant', 'state'] as const }

export async function getAssistantState(): Promise<AssistantState> {
  return (await api.get<AssistantState>('/shop/assistant/')).data
}

export async function askQuick(intent: QuickIntent): Promise<Answer> {
  return (await api.post<Answer>('/shop/assistant/quick/', { intent })).data
}

export async function lookupCustomer(query: string): Promise<Answer> {
  return (await api.post<Answer>('/shop/assistant/customer/', { query })).data
}

export interface ChatTurn {
  role: 'user' | 'assistant'
  content: string
}

/** Turns sent as context with a follow-up question (the backend accepts at most 6). */
export const CHAT_HISTORY = 6

export async function askFree(question: string, history: ChatTurn[]): Promise<{ answer: string }> {
  const body = { question, history: history.slice(-CHAT_HISTORY) }
  return (await api.post<{ answer: string }>('/shop/assistant/ask/', body)).data
}

export interface DraftProduct {
  id: Uuid
  code: string
  name: string
  unit: string
  price: Money
  stock: string
}

export interface DraftCustomer {
  id: Uuid
  name: string
  phone: string
  /** Shop admins only: agents never see customer balances. */
  balance?: Money
}

export interface OrderDraft {
  customer: { query: string; match: DraftCustomer | null; candidates: DraftCustomer[] }
  items: { query: string; quantity: string | null; match: DraftProduct | null; candidates: DraftProduct[] }[]
  payment: 'credit' | 'cash' | 'partial' | 'unknown'
  paid_amount: Money
}

export async function getOrderDraftState(): Promise<{ configured: boolean }> {
  return (await api.get<{ configured: boolean }>('/shop/assistant/order-draft/')).data
}

/** The sentence is only read and matched: nothing is created until the order form is sent. */
export async function parseOrderDraft(text: string): Promise<OrderDraft> {
  return (await api.post<OrderDraft>('/shop/assistant/order-draft/', { text })).data
}

import type { IsoDateTime, Money, Uuid } from '@/shared/api/types'

export interface Agent {
  id: Uuid
  username: string
  full_name: string
  phone: string
  is_active: boolean
  must_change_password: boolean
  last_seen_at: IsoDateTime | null
  created_at: IsoDateTime
}

export interface AgentInput {
  username: string
  full_name: string
  phone: string
}

export interface ActiveAgent {
  agent_id: Uuid
  name: string
  username: string
  phone: string
  orders_today: number
  total_today: Money
  last_seen_at: IsoDateTime | null
  online: boolean
}

export interface LiveLocation {
  agent_id: Uuid
  name: string
  latitude: string
  longitude: string
  accuracy: number
  recorded_at: IsoDateTime
  online: boolean
}

export interface RoutePoint {
  latitude: string
  longitude: string
  accuracy: number
  recorded_at: IsoDateTime
  /** false = accuracy worse than 200 m: shown as a faint dot, not part of the line. */
  accurate: boolean
}

export interface AgentStats {
  agent_id: Uuid
  name: string
  is_active: boolean
  orders_count: number
  revenue: Money
  profit: Money
  prev_orders_count: number
  prev_revenue: Money
  prev_profit: Money
  revenue_change_pct: number | null
  profit_change_pct: number | null
}

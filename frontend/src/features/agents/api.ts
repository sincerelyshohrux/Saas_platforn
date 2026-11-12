import { cleanParams } from '@/features/admin/api'
import { api } from '@/shared/api/client'
import type { Paginated, Uuid } from '@/shared/api/types'

import type { ActiveAgent, Agent, AgentInput, AgentStats, LiveLocation, RoutePoint } from './types'

/** Agents and drivers share one account API shape: '/agents/' or '/drivers/'. */
export type FieldUserBase = 'agents' | 'drivers'

export async function listAgents(
  params: { page: number; page_size: number; search?: string },
  base: FieldUserBase = 'agents',
): Promise<Paginated<Agent>> {
  const { data } = await api.get<Paginated<Agent>>(`/${base}/`, { params: cleanParams(params) })
  return data
}

export async function createAgent(
  input: AgentInput,
  base: FieldUserBase = 'agents',
): Promise<{ agent: Agent; temp_password: string }> {
  const { data } = await api.post<{ agent: Agent; temp_password: string }>(`/${base}/`, cleanParams(input))
  return data
}

export async function updateAgent(
  id: Uuid,
  input: Pick<AgentInput, 'full_name' | 'phone'>,
  base: FieldUserBase = 'agents',
): Promise<Agent> {
  const { data } = await api.patch<Agent>(`/${base}/${id}/`, input)
  return data
}

export async function resetAgentPassword(id: Uuid, base: FieldUserBase = 'agents'): Promise<string> {
  const { data } = await api.post<{ temp_password: string }>(`/${base}/${id}/reset-password/`)
  return data.temp_password
}

export async function toggleAgent(id: Uuid, base: FieldUserBase = 'agents'): Promise<Agent> {
  const { data } = await api.post<Agent>(`/${base}/${id}/toggle-active/`)
  return data
}

export async function getActiveAgents(): Promise<ActiveAgent[]> {
  const { data } = await api.get<ActiveAgent[]>('/agents/active/')
  return data
}

export async function getAgentStats(month?: string): Promise<AgentStats[]> {
  const { data } = await api.get<AgentStats[]>('/agents/stats/', { params: cleanParams({ month }) })
  return data
}

export async function getLiveLocations(): Promise<LiveLocation[]> {
  const { data } = await api.get<LiveLocation[]>('/agents/live-locations/')
  return data
}

export async function getRoute(id: Uuid, date: string): Promise<RoutePoint[]> {
  const { data } = await api.get<RoutePoint[]>(`/agents/${id}/route/`, { params: { date } })
  return data
}

export async function sendLocation(point: {
  latitude: string
  longitude: string
  accuracy: number
}): Promise<void> {
  await api.post('/agents/location/', point)
}

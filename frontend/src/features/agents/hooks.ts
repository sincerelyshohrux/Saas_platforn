import { keepPreviousData, useMutation, useQuery, useQueryClient } from '@tanstack/react-query'

import type { Uuid } from '@/shared/api/types'

import {
  createAgent,
  getActiveAgents,
  getAgentStats,
  getLiveLocations,
  getRoute,
  listAgents,
  resetAgentPassword,
  toggleAgent,
  updateAgent,
} from './api'
import type { AgentInput } from './types'

export const agentKeys = { all: ['agents'] as const }
const LIVE_INTERVAL = 15_000

export function useAgents(params: { page: number; page_size: number; search?: string }) {
  return useQuery({
    queryKey: [...agentKeys.all, 'list', params],
    queryFn: () => listAgents(params),
    placeholderData: keepPreviousData,
  })
}

export function useActiveAgents() {
  return useQuery({
    queryKey: [...agentKeys.all, 'active'],
    queryFn: getActiveAgents,
    refetchInterval: 60_000,
  })
}

export function useAgentStats(month?: string) {
  return useQuery({
    queryKey: [...agentKeys.all, 'stats', month],
    queryFn: () => getAgentStats(month),
    placeholderData: keepPreviousData,
  })
}

/** Live map: polled every 15 s while the tab is visible. */
export function useLiveLocations(enabled: boolean) {
  return useQuery({
    queryKey: [...agentKeys.all, 'live'],
    queryFn: getLiveLocations,
    enabled,
    refetchInterval: LIVE_INTERVAL,
  })
}

export function useRoute(agentId: Uuid | null, date: string) {
  return useQuery({
    queryKey: [...agentKeys.all, 'route', agentId, date],
    queryFn: () => getRoute(agentId as Uuid, date),
    enabled: agentId !== null,
  })
}

function useInvalidateAgents() {
  const queryClient = useQueryClient()
  return () => queryClient.invalidateQueries({ queryKey: agentKeys.all })
}

export function useCreateAgent() {
  const invalidate = useInvalidateAgents()
  return useMutation({ mutationFn: (input: AgentInput) => createAgent(input), onSuccess: invalidate })
}

export function useUpdateAgent() {
  const invalidate = useInvalidateAgents()
  return useMutation({
    mutationFn: ({ id, input }: { id: Uuid; input: Pick<AgentInput, 'full_name' | 'phone'> }) =>
      updateAgent(id, input),
    onSuccess: invalidate,
  })
}

export function useToggleAgent() {
  const invalidate = useInvalidateAgents()
  return useMutation({ mutationFn: toggleAgent, onSuccess: invalidate })
}

export function useResetAgentPassword() {
  return useMutation({ mutationFn: resetAgentPassword })
}

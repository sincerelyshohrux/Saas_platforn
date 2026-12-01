import { cleanParams } from '@/features/admin/api'

import { api } from '@/shared/api/client'
import type { Paginated, Uuid } from '@/shared/api/types'

import type { Lead, LeadFilter, LeadInput, LeadSummary, LeadUpdate } from './types'

export const leadKeys = {
  all: ['leads'] as const,
  list: (status: LeadFilter, search: string, page: number) =>
    [...leadKeys.all, 'list', status, search, page] as const,
  summary: () => [...leadKeys.all, 'summary'] as const,
}

export async function submitLead(input: LeadInput): Promise<void> {
  await api.post('/leads/', input)
}

export async function listLeads(status: LeadFilter, search: string, page: number): Promise<Paginated<Lead>> {
  const { data } = await api.get<Paginated<Lead>>('/admin/leads/', {
    params: cleanParams({ status, search: search.trim(), page }),
  })
  return data
}

export async function getLeadSummary(): Promise<LeadSummary> {
  const { data } = await api.get<LeadSummary>('/admin/leads/summary/')
  return data
}

export async function updateLead(id: Uuid, input: LeadUpdate): Promise<Lead> {
  const { data } = await api.patch<Lead>(`/admin/leads/${id}/`, input)
  return data
}

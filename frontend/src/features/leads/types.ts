import type { IsoDateTime, Uuid } from '@/shared/api/types'

export const BUSINESS_TYPES = ['trade', 'cafe', 'salon', 'clinic', 'other'] as const
export type BusinessType = (typeof BUSINESS_TYPES)[number]

export const LEAD_SOURCES = ['site', 'instagram', 'telegram', 'other'] as const
export type LeadSource = (typeof LEAD_SOURCES)[number]

export const LEAD_STATUSES = ['new', 'contacted', 'won', 'lost'] as const
export type LeadStatus = (typeof LEAD_STATUSES)[number]
export type LeadFilter = LeadStatus | 'all'

export type LeadLanguage = 'uz' | 'ru' | 'en'

/** Public landing form payload. `website` is the honeypot: people never see or fill it. */
export interface LeadInput {
  name: string
  phone: string
  business_type: BusinessType
  business_name: string
  message: string
  source: LeadSource
  language: LeadLanguage
  website: string
}

export interface Lead {
  id: Uuid
  name: string
  /** Empty for Instagram leads (a keyword comment): they are reached through `instagram_username`. */
  phone: string
  instagram_username: string
  business_type: BusinessType
  business_name: string
  message: string
  source: LeadSource
  language: LeadLanguage
  status: LeadStatus
  note: string
  contacted_at: IsoDateTime | null
  handled_by_name: string
  created_at: IsoDateTime
  updated_at: IsoDateTime
}

export type LeadSummary = Record<LeadFilter, number>

export interface LeadUpdate {
  status?: LeadStatus
  note?: string
}

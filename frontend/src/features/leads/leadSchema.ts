import { z } from 'zod'

import i18n from '@/shared/i18n'
import { formatPhone, normalizePhone } from '@/shared/utils/phone'

import {
  BUSINESS_TYPES,
  type Lead,
  type LeadInput,
  type LeadLanguage,
  type LeadSource,
  type LeadStatus,
} from './types'

export function leadSchema() {
  return z.object({
    name: z.string().trim().min(2, i18n.t('landing.v_name')).max(120),
    phone: z
      .string()
      .trim()
      .refine((value) => normalizePhone(value) !== null, i18n.t('landing.v_phone')),
    business_type: z.enum(BUSINESS_TYPES, { message: i18n.t('landing.v_business') }),
    business_name: z.string().trim().max(120),
    message: z.string().trim().max(500),
    website: z.string(),
  })
}

export type LeadForm = z.input<ReturnType<typeof leadSchema>>

export const EMPTY_LEAD_FORM: LeadForm = {
  name: '',
  phone: '',
  business_type: '' as LeadForm['business_type'],
  business_name: '',
  message: '',
  website: '',
}

/** Parsed form → API payload: E.164 phone plus where the visitor came from and the page language. */
export function toLeadInput(
  form: z.output<ReturnType<typeof leadSchema>>,
  source: LeadSource,
  language: LeadLanguage,
): LeadInput {
  return { ...form, phone: normalizePhone(form.phone) ?? form.phone, source, language }
}

/**
 * Where the visitor came from: `?src=` or `?utm_source=` (the Instagram bio link is `…/?src=instagram`).
 * Unknown or missing → "site".
 */
export function leadSource(search: string): LeadSource {
  const params = new URLSearchParams(search)
  const raw = (params.get('src') ?? params.get('utm_source') ?? '').trim().toLowerCase()
  if (['instagram', 'ig', 'insta'].includes(raw)) return 'instagram'
  if (['telegram', 'tg'].includes(raw)) return 'telegram'
  return 'site'
}

export function leadLanguage(language: string): LeadLanguage {
  return language === 'ru' || language === 'en' ? language : 'uz'
}

export const STATUS_TONE: Record<LeadStatus, 'info' | 'warning' | 'success' | 'neutral'> = {
  new: 'info',
  contacted: 'warning',
  won: 'success',
  lost: 'neutral',
}

/** "+998901234567" → "tel:+998901234567"; "998…" without a plus is fixed too. */
export function telHref(phone: string): string {
  return `tel:${normalizePhone(phone) ?? phone}`
}

/** How to reach a lead: a phone call, or the Instagram profile for a lead from a keyword comment. */
export function contactOf(lead: Pick<Lead, 'phone' | 'instagram_username'>): {
  kind: 'phone' | 'instagram'
  href: string
  label: string
} {
  if (lead.phone) return { kind: 'phone', href: telHref(lead.phone), label: formatPhone(lead.phone) }
  const username = lead.instagram_username.replace(/^@/, '')
  return {
    kind: 'instagram',
    href: `https://instagram.com/${encodeURIComponent(username)}`,
    label: `@${username}`,
  }
}

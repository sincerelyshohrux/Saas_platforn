import { describe, expect, it } from 'vitest'

import {
  contactOf,
  EMPTY_LEAD_FORM,
  leadLanguage,
  leadSchema,
  leadSource,
  STATUS_TONE,
  telHref,
  toLeadInput,
} from './leadSchema'
import { LEAD_STATUSES } from './types'

const valid = {
  name: '  Aziz Karimov ',
  phone: '90 123 45 67',
  business_type: 'trade' as const,
  business_name: ' Baraka Savdo ',
  message: '',
  website: '',
}

describe('leadSchema', () => {
  it('accepts a valid form and builds the payload', () => {
    const parsed = leadSchema().parse(valid)
    expect(toLeadInput(parsed, 'instagram', 'ru')).toEqual({
      name: 'Aziz Karimov',
      phone: '+998901234567',
      business_type: 'trade',
      business_name: 'Baraka Savdo',
      message: '',
      website: '',
      source: 'instagram',
      language: 'ru',
    })
  })

  it.each([
    [{ name: 'A' }, 'name'],
    [{ name: '   ' }, 'name'],
    [{ phone: '123' }, 'phone'],
    [{ phone: '' }, 'phone'],
    [{ phone: '+7 999 123 45 67' }, 'phone'],
    [{ business_type: '' }, 'business_type'],
    [{ business_type: 'bank' }, 'business_type'],
    [{ business_name: 'x'.repeat(121) }, 'business_name'],
    [{ message: 'x'.repeat(501) }, 'message'],
  ])('rejects %o on %s', (patch, field) => {
    const result = leadSchema().safeParse({ ...valid, ...patch })
    expect(result.success).toBe(false)
    expect(result.error?.issues.map((issue) => issue.path[0])).toContain(field)
  })

  it('starts empty and invalid', () => {
    const result = leadSchema().safeParse(EMPTY_LEAD_FORM)
    expect(result.success).toBe(false)
    expect(result.error?.issues.map((issue) => issue.path[0]).sort()).toEqual([
      'business_type',
      'name',
      'phone',
    ])
  })

  it('keeps the honeypot value so the server can drop the request', () => {
    const parsed = leadSchema().parse({ ...valid, website: 'http://spam.example' })
    expect(toLeadInput(parsed, 'site', 'uz').website).toBe('http://spam.example')
  })
})

describe('leadSource', () => {
  it.each([
    ['?src=instagram', 'instagram'],
    ['?src=IG', 'instagram'],
    ['?utm_source=insta&utm_medium=bio', 'instagram'],
    ['?src=tg', 'telegram'],
    ['?utm_source=Telegram', 'telegram'],
    ['?src=facebook', 'site'],
    ['', 'site'],
    ['?src=%20instagram%20', 'instagram'],
  ])('%s → %s', (search, expected) => {
    expect(leadSource(search)).toBe(expected)
  })

  it('prefers src over utm_source', () => {
    expect(leadSource('?src=telegram&utm_source=instagram')).toBe('telegram')
  })
})

describe('helpers', () => {
  it('maps the page language to a supported one', () => {
    expect(leadLanguage('ru')).toBe('ru')
    expect(leadLanguage('en')).toBe('en')
    expect(leadLanguage('uz')).toBe('uz')
    expect(leadLanguage('de')).toBe('uz')
  })

  it('builds a dialable link', () => {
    expect(telHref('+998901234567')).toBe('tel:+998901234567')
    expect(telHref('998901234567')).toBe('tel:+998901234567')
    expect(telHref('12345')).toBe('tel:12345')
  })

  it('has a badge tone for every status', () => {
    expect(Object.keys(STATUS_TONE).sort()).toEqual([...LEAD_STATUSES].sort())
  })
})

describe('contactOf', () => {
  it('calls a lead with a phone', () => {
    expect(contactOf({ phone: '+998901234567', instagram_username: '' })).toEqual({
      kind: 'phone',
      href: 'tel:+998901234567',
      label: '+998 90 123 45 67',
    })
  })

  it('opens the Instagram profile of a comment lead', () => {
    expect(contactOf({ phone: '', instagram_username: '@aziz.shop' })).toEqual({
      kind: 'instagram',
      href: 'https://instagram.com/aziz.shop',
      label: '@aziz.shop',
    })
  })
})

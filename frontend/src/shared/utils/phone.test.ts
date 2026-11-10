import { describe, expect, it } from 'vitest'

import { formatPhone, normalizePhone } from './phone'

describe('normalizePhone', () => {
  it.each([
    ['90 123 45 67', '+998901234567'],
    ['+998 (90) 123-45-67', '+998901234567'],
    ['998901234567', '+998901234567'],
  ])('%s → %s', (raw, expected) => {
    expect(normalizePhone(raw)).toBe(expected)
  })

  it.each(['', '12345', '+7 900 123 45 67', '99890123456789'])('rejects %s', (raw) => {
    expect(normalizePhone(raw)).toBeNull()
  })
})

describe('formatPhone', () => {
  it('formats E.164 numbers', () => {
    expect(formatPhone('+998901234567')).toBe('+998 90 123 45 67')
    expect(formatPhone(null)).toBe('—')
    expect(formatPhone('weird')).toBe('weird')
  })
})

import { describe, expect, it } from 'vitest'

import { formatDate, formatDateTime, fromLocalInput, toLocalInput } from './date'

describe('date formatting in Asia/Tashkent', () => {
  it('converts UTC to Tashkent (+05:00)', () => {
    expect(formatDateTime('2026-11-09T20:30:00Z')).toBe('10.11.2026 01:30')
  })

  it('keeps plain dates unchanged', () => {
    expect(formatDate('2026-11-09')).toBe('09.11.2026')
    expect(formatDate('2026-11-09T20:30:00Z')).toBe('10.11.2026')
  })

  it('handles empty values', () => {
    expect(formatDateTime(null)).toBe('—')
    expect(formatDate(undefined)).toBe('—')
  })

  it('round-trips datetime-local values in Tashkent time', () => {
    expect(fromLocalInput('2026-11-10T09:00')).toBe('2026-11-10T04:00:00.000Z')
    expect(toLocalInput('2026-11-10T04:00:00Z')).toBe('2026-11-10T09:00')
    expect(fromLocalInput('')).toBeNull()
    expect(toLocalInput(null)).toBe('')
  })
})

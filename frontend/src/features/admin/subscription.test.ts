import { describe, expect, it } from 'vitest'

import { dayjs } from '@/shared/utils/date'

import { previewGiftEnd, previewNewEnd } from './subscription'

const NOW = dayjs('2026-11-09T07:00:00Z')

describe('previewNewEnd', () => {
  it('counts from now when expired', () => {
    expect(previewNewEnd('2026-10-01T00:00:00Z', '1m', NOW)).toBe('2026-12-09T07:00:00.000Z')
  })

  it('counts from the current end when still active', () => {
    expect(previewNewEnd('2026-11-14T07:00:00Z', '3m', NOW)).toBe('2027-02-14T07:00:00.000Z')
  })

  it('counts from now when the shop is currently unlimited', () => {
    expect(previewNewEnd(null, '1y', NOW)).toBe('2027-11-09T07:00:00.000Z')
  })

  it('returns null for unlimited', () => {
    expect(previewNewEnd('2026-11-14T07:00:00Z', 'unlimited', NOW)).toBeNull()
  })
})

describe('previewGiftEnd', () => {
  it('adds days to the current end or to now', () => {
    expect(previewGiftEnd('2026-11-14T07:00:00Z', 15, NOW)).toBe('2026-11-29T07:00:00.000Z')
    expect(previewGiftEnd('2026-10-01T00:00:00Z', 7, NOW)).toBe('2026-11-16T07:00:00.000Z')
    expect(previewGiftEnd(null, 7, NOW)).toBeNull()
  })

  it('supports six months', () => {
    expect(previewNewEnd('2026-10-01T00:00:00Z', '6m', NOW)).toBe('2027-05-09T07:00:00.000Z')
  })
})

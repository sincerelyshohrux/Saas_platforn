import { describe, expect, it } from 'vitest'

import { dailyPoints, monthLabel, monthRange } from './chartData'

describe('analytics chart data', () => {
  it('keeps exact money for the tooltip', () => {
    const [point] = dailyPoints([
      { date: '2026-11-03', orders_count: 1, revenue: '753015.30', profit: '1.00' },
    ])
    expect(point?.label).toBe('3')
    expect(point?.values.revenue).toBe(753015.3)
    expect(point?.display.revenue?.replace(/\s/g, ' ')).toContain('753 015,30')
  })

  it('clamps the current month to today', () => {
    expect(monthRange('2026-11', '2026-11-10')).toEqual({ from: '2026-11-01', to: '2026-11-10' })
    expect(monthRange('2026-10', '2026-11-10')).toEqual({ from: '2026-10-01', to: '2026-10-31' })
  })

  it('names months from the translations', () => {
    expect(monthLabel('2026-11')).toBe('Noy')
    expect(monthLabel('2026-11', 'long')).toBe('Noyabr 2026')
    expect(monthLabel('bad')).toBe('bad')
  })
})

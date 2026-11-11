import { describe, expect, it } from 'vitest'

import { barPath, domain, labelStep, niceCeil, ticks } from './chartMath'

describe('chart math', () => {
  it('rounds axis maxima to nice numbers', () => {
    expect(niceCeil(0)).toBe(0)
    expect(niceCeil(87)).toBe(100)
    expect(niceCeil(120)).toBe(200)
    expect(niceCeil(230)).toBe(250)
    expect(niceCeil(4100)).toBe(5000)
    expect(niceCeil(753015.3)).toBe(1000000)
  })

  it('keeps zero on the axis and handles negatives', () => {
    expect(domain([])).toEqual({ min: 0, max: 1, step: 0.25 })
    expect(domain([120, 40])).toEqual({ min: 0, max: 150, step: 50 })
    expect(domain([300, -12500])).toEqual({ min: -15000, max: 5000, step: 5000 })
    expect(ticks(0, 200, 50)).toEqual([0, 50, 100, 150, 200])
    expect(ticks(-15000, 5000, 5000)).toEqual([-15000, -10000, -5000, 0, 5000])
  })

  it('thins labels', () => {
    expect(labelStep(30, 8)).toBe(4)
    expect(labelStep(5, 8)).toBe(1)
  })

  it('draws bars rounded only at the data end', () => {
    expect(barPath(10, 8, 100, 40)).toBe('M10,100 L10,44 Q10,40 14,40 L14,40 Q18,40 18,44 L18,100 Z')
    expect(barPath(10, 8, 100, 140)).toContain('L10,136')
    expect(barPath(10, 8, 100, 100)).toBe('')
  })
})

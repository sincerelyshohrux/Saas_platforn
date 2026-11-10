import { describe, expect, it } from 'vitest'

import { formatQuantity, parseQuantityInput } from './quantity'

describe('parseQuantityInput', () => {
  it.each([
    ['3', 'dona', '3'],
    ['007', 'dona', '7'],
    ['2,5', 'kg', '2.5'],
    ['2.505', 'litr', '2.505'],
    ['1.500', 'kg', '1.5'],
    ['100000', 'quti', '100000'],
  ] as const)('%s %s → %s', (raw, unit, expected) => {
    expect(parseQuantityInput(raw, unit)).toBe(expected)
  })

  it.each([
    ['2.5', 'dona'],
    ['0', 'dona'],
    ['0.000', 'kg'],
    ['-1', 'kg'],
    ['2.5055', 'kg'],
    ['100001', 'dona'],
    ['100000.5', 'kg'],
    ['abc', 'kg'],
    ['', 'kg'],
  ] as const)('rejects %s %s', (raw, unit) => {
    expect(parseQuantityInput(raw, unit)).toBeNull()
  })
})

describe('formatQuantity', () => {
  it('trims trailing zeros and uses comma', () => {
    expect(formatQuantity('2.500', 'kg')).toBe('2,5 kg')
    expect(formatQuantity('3.000', 'dona')).toBe('3 dona')
    expect(formatQuantity('10')).toBe('10')
  })
})

describe('isPositiveQuantity', () => {
  it('reads decimal quantity strings', async () => {
    const { isPositiveQuantity } = await import('./quantity')
    expect(isPositiveQuantity('0.000')).toBe(false)
    expect(isPositiveQuantity('0')).toBe(false)
    expect(isPositiveQuantity('0.001')).toBe(true)
    expect(isPositiveQuantity('12.500')).toBe(true)
    expect(isPositiveQuantity('-1')).toBe(false)
  })
})

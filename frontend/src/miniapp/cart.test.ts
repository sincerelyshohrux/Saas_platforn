import { describe, expect, it } from 'vitest'

import { stepQuantity } from './cart'

describe('stepQuantity', () => {
  it('steps by one and removes at zero', () => {
    expect(stepQuantity(undefined, 1)).toBe('1')
    expect(stepQuantity('1', 1)).toBe('2')
    expect(stepQuantity('1', -1)).toBeNull()
  })

  it('keeps fractional quantities exact', () => {
    expect(stepQuantity('2.5', 1)).toBe('3.5')
    expect(stepQuantity('0.3', 1)).toBe('1.3')
    expect(stepQuantity('0.5', -1)).toBeNull()
  })
})

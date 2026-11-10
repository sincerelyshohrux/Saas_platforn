import { describe, expect, it } from 'vitest'

import { stableKey } from './useDebounce'

describe('stableKey', () => {
  it('is equal for equal content regardless of object key order', () => {
    expect(stableKey([{ b: 1, a: '2' }])).toBe(stableKey([{ a: '2', b: 1 }]))
  })

  it('differs when array order differs', () => {
    expect(stableKey([1, 2])).not.toBe(stableKey([2, 1]))
  })

  it('handles nested objects', () => {
    expect(stableKey({ x: { z: 1, y: 2 } })).toBe('{"x":{"y":2,"z":1}}')
  })
})

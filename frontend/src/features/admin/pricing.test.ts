import { describe, expect, it } from 'vitest'

import { quotePrice } from './pricing'

describe('quotePrice (mirrors the backend quote)', () => {
  it('applies the multi-month discount', () => {
    expect(quotePrice('100000', '3m', '5')).toEqual({
      listPrice: '300000.00',
      discount: '15000.00',
      price: '285000.00',
      perMonth: '95000.00',
    })
    expect(quotePrice('100000', '1y', '20').price).toBe('960000.00')
  })

  it('rounds half up like the server', () => {
    const offer = quotePrice('99999.99', '1y', '12.5')
    expect(offer).toMatchObject({ listPrice: '1199999.88', discount: '149999.99', price: '1049999.89' })
    expect(offer.perMonth).toBe('87499.99')
  })

  it('handles a zero price', () => {
    expect(quotePrice('0', '6m', '10').price).toBe('0.00')
  })
})

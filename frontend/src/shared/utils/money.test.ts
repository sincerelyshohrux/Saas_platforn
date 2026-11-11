import { describe, expect, it } from 'vitest'

import {
  addMoney,
  compareMoney,
  formatMoney,
  fromTiyin,
  parseMoneyInput,
  subtractMoney,
  toTiyin,
} from './money'

describe('tiyin conversion', () => {
  it.each([
    ['12500.00', 1_250_000],
    ['12500.5', 1_250_050],
    ['0.01', 1],
    ['0', 0],
    ['-3.10', -310],
    ['999999999999.99', 99_999_999_999_999],
  ])('toTiyin(%s) = %d', (input, expected) => {
    expect(toTiyin(input)).toBe(expected)
  })

  it.each(['', 'abc', '1.234', '1,5', '1e5', '1000000000000.00'])('toTiyin rejects %s', (input) => {
    expect(() => toTiyin(input)).toThrow()
  })

  it('round-trips', () => {
    expect(fromTiyin(toTiyin('12500.50'))).toBe('12500.50')
    expect(fromTiyin(-5)).toBe('-0.05')
    expect(fromTiyin(0)).toBe('0.00')
  })

  it('does exact arithmetic (no float drift)', () => {
    expect(addMoney('0.10', '0.20')).toBe('0.30')
    expect(subtractMoney('100000.00', '33333.33')).toBe('66666.67')
    expect(compareMoney('10.00', '9.99')).toBe(1)
    expect(compareMoney('10', '10.00')).toBe(0)
  })
})

describe('parseMoneyInput', () => {
  it.each([
    ['12500', '12500.00'],
    ['12 500', '12500.00'],
    ['12500,50', '12500.50'],
    ['12500.5', '12500.50'],
    ['0', '0.00'],
    ['12.500', '12500.00'],
    ['1,234', '1234.00'],
    ['1.250.000', '1250000.00'],
    ['1 250 000,75', '1250000.75'],
    ['3.000,50', '3000.50'],
    ['3,000.50', '3000.50'],
    ['12 500,55', '12500.55'],
    [',5', '0.50'],
  ])('%s → %s', (input, expected) => {
    expect(parseMoneyInput(input)).toBe(expected)
  })

  it.each(['', 'abc', '-5', ',123', '1.2345', '12,5,0', '1,23,456', '1.234,5,6', '1e3'])(
    'rejects %s',
    (input) => {
      expect(parseMoneyInput(input)).toBeNull()
    },
  )
})

describe('formatMoney', () => {
  it('groups thousands and hides zero tiyin', () => {
    expect(formatMoney('12500.00')).toBe('12 500 so‘m')
    expect(formatMoney('1234567.50', { currency: false })).toBe('1 234 567,50')
    expect(formatMoney('-500.00', { currency: false })).toBe('−500')
    expect(formatMoney(null)).toBe('—')
  })
})

describe('formatCompact', () => {
  it('shortens axis numbers', async () => {
    const { formatCompact } = await import('./money')
    expect(formatCompact(0)).toBe('0')
    expect(formatCompact(950)).toBe('950')
    expect(formatCompact(1500)).toBe('1,5 ming')
    expect(formatCompact(1250000)).toBe('1,3 mln')
    expect(formatCompact(25000000)).toBe('25 mln')
    expect(formatCompact(-12500)).toBe('−13 ming')
  })
})

describe('multiplyMoney', () => {
  it('matches the backend line total', async () => {
    const { multiplyMoney } = await import('./money')
    expect(multiplyMoney('13000.10', '60')).toBe('780006.00')
    expect(multiplyMoney('14000', '2.5')).toBe('35000.00')
    expect(multiplyMoney('1500.50', '4')).toBe('6002.00')
    expect(multiplyMoney('0.01', '0.5')).toBe('0.01') // half up
    expect(multiplyMoney('999.99', '0.333')).toBe('333.00')
  })
})

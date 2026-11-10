import { describe, expect, it } from 'vitest'

import { budgetPercent, exampleBonus, fromMilli, toMilli } from './utils'

describe('bonus utils', () => {
  it('converts quantities to thousandths and back', () => {
    expect(toMilli('12.500')).toBe(12500)
    expect(toMilli('3')).toBe(3000)
    expect(toMilli('0.001')).toBe(1)
    expect(toMilli('-2.5')).toBe(-2500)
    expect(fromMilli(2500)).toBe('2.5')
    expect(fromMilli(3000)).toBe('3')
    expect(fromMilli(1)).toBe('0.001')
  })

  it('computes the budget share', () => {
    expect(budgetPercent('0.000', null)).toBeNull()
    expect(budgetPercent('25.000', '100.000')).toBe(25)
    expect(budgetPercent('150.000', '100.000')).toBe(100)
    expect(budgetPercent('1.000', '3.000')).toBe(33)
    expect(budgetPercent('0', '0')).toBe(100)
  })

  it('applies tiers greedily like the backend engine', () => {
    const tiers = [
      { buy: 10_000, bonus: 1_000, repeatable: true },
      { buy: 50_000, bonus: 7_000, repeatable: false },
    ]
    expect(exampleBonus('60', tiers)).toBe(8_000)
    expect(exampleBonus('100', tiers)).toBe(12_000)
    expect(exampleBonus('25', [{ buy: 10_000, bonus: 1_000, repeatable: true }])).toBe(2_000)
    expect(exampleBonus('35', [{ buy: 10_000, bonus: 2_000, repeatable: false }])).toBe(2_000)
    expect(exampleBonus('9', [{ buy: 10_000, bonus: 1_000, repeatable: true }])).toBe(0)
    expect(exampleBonus('25.5', [{ buy: 10_000, bonus: 500, repeatable: true }])).toBe(1_000)
  })
})

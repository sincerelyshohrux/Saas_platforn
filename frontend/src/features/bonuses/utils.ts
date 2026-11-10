import type { Quantity } from '@/shared/api/types'

/** "12.500" → 12500 (thousandths). Quantities have 3 decimals and stay far below 2^53. */
export function toMilli(value: Quantity): number {
  const negative = value.startsWith('-')
  const [whole = '0', frac = ''] = value.replace('-', '').split('.')
  const milli = Number(whole) * 1000 + Number(frac.padEnd(3, '0').slice(0, 3))
  return negative ? -milli : milli
}

/** Share of the budget already given away, 0–100 (null for an unlimited budget). */
export function budgetPercent(used: Quantity, total: Quantity | null): number | null {
  if (total === null) return null
  const totalMilli = toMilli(total)
  if (totalMilli <= 0) return 100
  return Math.min(100, Math.max(0, Math.round((toMilli(used) * 100) / totalMilli)))
}

export interface Tier {
  buy: number
  bonus: number
  repeatable: boolean
}

/**
 * Same greedy rule as the backend engine, for the live example in the rule form (one tier, no budget).
 * Works in thousandths to stay exact.
 */
export function exampleBonus(quantity: Quantity, tiers: Tier[]): number {
  let remaining = toMilli(quantity)
  let total = 0
  for (const tier of [...tiers].sort((a, b) => b.buy - a.buy || b.bonus - a.bonus)) {
    if (tier.buy <= 0 || tier.bonus <= 0 || remaining < tier.buy) continue
    const times = tier.repeatable ? Math.floor(remaining / tier.buy) : 1
    remaining -= times * tier.buy
    total += times * tier.bonus
  }
  return total
}

/** Thousandths → decimal string ("2500" → "2.5", "3000" → "3"). */
export function fromMilli(milli: number): string {
  const whole = Math.trunc(milli / 1000)
  const frac = String(Math.abs(milli % 1000))
    .padStart(3, '0')
    .replace(/0+$/, '')
  return frac ? `${whole}.${frac}` : String(whole)
}

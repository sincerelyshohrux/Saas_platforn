import { fromTiyin, toTiyin } from '@/shared/utils/money'

import type { PricedPeriod } from './types'

const MONTHS: Record<PricedPeriod, number> = { '1m': 1, '3m': 3, '6m': 6, '1y': 12 }

/** Integer division rounding half up (inputs are non-negative). */
function divHalfUp(numerator: bigint, denominator: bigint): bigint {
  return (numerator * 2n + denominator) / (denominator * 2n)
}

/**
 * Live preview of the server quote (shops/pricing.py) in exact integer tiyin:
 * list = monthly × months; discount = round(list × percent / 100); price = list − discount.
 */
export function quotePrice(monthly: string, period: PricedPeriod, percent: string) {
  const months = BigInt(MONTHS[period])
  const list = BigInt(toTiyin(monthly)) * months
  const basisPoints = BigInt(Math.round(Number(percent) * 100))
  const discount = divHalfUp(list * basisPoints, 10_000n)
  const price = list - discount
  return {
    listPrice: fromTiyin(Number(list)),
    discount: fromTiyin(Number(discount)),
    price: fromTiyin(Number(price)),
    perMonth: fromTiyin(Number(divHalfUp(price, months))),
  }
}

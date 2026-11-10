import type { TierInput } from './types'

/** Ready-made tier sets shown as one-click chips in the bulk rule form. */
export const TIER_TEMPLATES: ReadonlyArray<{ id: string; tiers: TierInput[] }> = [
  { id: '10_1', tiers: [{ buy_qty: '10', bonus_qty: '1', is_repeatable: true }] },
  { id: '5_1', tiers: [{ buy_qty: '5', bonus_qty: '1', is_repeatable: true }] },
  { id: '10_2', tiers: [{ buy_qty: '10', bonus_qty: '2', is_repeatable: true }] },
  {
    id: '10_1_50_7',
    tiers: [
      { buy_qty: '50', bonus_qty: '7', is_repeatable: false },
      { buy_qty: '10', bonus_qty: '1', is_repeatable: true },
    ],
  },
]

/** "10 → 1 · 50 → 7" */
export function tiersLabel(tiers: readonly TierInput[]): string {
  return [...tiers]
    .sort((a, b) => Number(a.buy_qty) - Number(b.buy_qty))
    .map((tier) => `${tier.buy_qty} → ${tier.bonus_qty}`)
    .join(' · ')
}

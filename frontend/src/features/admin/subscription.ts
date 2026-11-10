import { dayjs } from '@/shared/utils/date'

import type { ExtendPeriod } from './types'

const PERIOD_MONTHS: Record<Exclude<ExtendPeriod, 'unlimited'>, number> = {
  '1m': 1,
  '3m': 3,
  '6m': 6,
  '1y': 12,
}

/**
 * Preview of the new end date, mirroring the backend rule:
 * start from the later of now and the current end; "unlimited" → null.
 */
export function previewNewEnd(currentEnd: string | null, period: ExtendPeriod, now = dayjs()): string | null {
  if (period === 'unlimited') return null
  const current = currentEnd ? dayjs(currentEnd) : null
  const start = current && current.isAfter(now) ? current : now
  return start.add(PERIOD_MONTHS[period], 'month').toISOString()
}

/** Gift days are added to the later of now and the current end (unlimited shops cannot get gifts). */
export function previewGiftEnd(currentEnd: string | null, days: number, now = dayjs()): string | null {
  if (currentEnd === null) return null
  const current = dayjs(currentEnd)
  const start = current.isAfter(now) ? current : now
  return start.add(days, 'day').toISOString()
}

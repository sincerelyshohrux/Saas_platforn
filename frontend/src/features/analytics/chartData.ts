import i18n from '@/shared/i18n'
import type { ChartPoint } from '@/shared/ui/charts/BarChart'
import { dayjs, formatDate } from '@/shared/utils/date'
import { formatMoney } from '@/shared/utils/money'

import type { DailyRow, MonthlyRow } from './types'

/** Money strings become numbers ONLY for bar heights; the tooltip keeps the exact formatted string. */
export function dailyPoints(rows: DailyRow[], keys: Array<'revenue' | 'profit'> = ['revenue']): ChartPoint[] {
  return rows.map((row) => ({
    label: String(Number(row.date.slice(8, 10))),
    title: formatDate(row.date),
    values: Object.fromEntries(keys.map((key) => [key, Number(row[key])])),
    display: Object.fromEntries(keys.map((key) => [key, formatMoney(row[key])])),
  }))
}

const MONTH_NUMBERS = [1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12] as const

/** "2026-11" → "Noy" / "Noyabr 2026" from our own translations (browsers lack Uzbek month data). */
export function monthLabel(month: string, style: 'short' | 'long' = 'short'): string {
  const number = MONTH_NUMBERS.find((value) => value === Number(month.slice(5, 7)))
  if (!number) return month
  return style === 'short'
    ? i18n.t(`months.short_${number}`)
    : `${i18n.t(`months.long_${number}`)} ${month.slice(0, 4)}`
}

export function monthlyPoints(rows: MonthlyRow[]): ChartPoint[] {
  return rows.map((row) => ({
    label: monthLabel(row.month),
    title: monthLabel(row.month, 'long'),
    values: { revenue: Number(row.revenue), profit: Number(row.profit) },
    display: { revenue: formatMoney(row.revenue), profit: formatMoney(row.profit) },
  }))
}

/** "2026-11" → first and last day (last = today for the current month). */
export function monthRange(month: string, today: string): { from: string; to: string } {
  const start = dayjs(`${month}-01`)
  const end = start.endOf('month').format('YYYY-MM-DD')
  return { from: start.format('YYYY-MM-DD'), to: end > today ? today : end }
}

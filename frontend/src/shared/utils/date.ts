import dayjs from 'dayjs'
import timezone from 'dayjs/plugin/timezone'
import utc from 'dayjs/plugin/utc'

dayjs.extend(utc)
dayjs.extend(timezone)

export const APP_TZ = 'Asia/Tashkent'

/** ISO UTC string → "09.11.2026 13:45" in Tashkent time. */
export function formatDateTime(iso: string | null | undefined): string {
  if (!iso) return '—'
  return dayjs(iso).tz(APP_TZ).format('DD.MM.YYYY HH:mm')
}

/** ISO UTC string or "YYYY-MM-DD" → "09.11.2026". */
export function formatDate(value: string | null | undefined): string {
  if (!value) return '—'
  const parsed = /^\d{4}-\d{2}-\d{2}$/.test(value) ? dayjs(value) : dayjs(value).tz(APP_TZ)
  return parsed.format('DD.MM.YYYY')
}

/** Current Tashkent date as "YYYY-MM-DD" (for API date params). */
export function todayInTashkent(): string {
  return dayjs().tz(APP_TZ).format('YYYY-MM-DD')
}

/** Days from today (Tashkent) to a "YYYY-MM-DD" date: negative = in the past. */
export function daysUntil(date: string): number {
  return dayjs(date).diff(dayjs(todayInTashkent()), 'day')
}

/** Current Tashkent month as "YYYY-MM". */
export function currentMonth(): string {
  return dayjs().tz(APP_TZ).format('YYYY-MM')
}

export { dayjs }

/** `<input type="datetime-local">` value (Tashkent wall time) → ISO UTC; "" → null. */
export function fromLocalInput(value: string): string | null {
  if (!value) return null
  return dayjs.tz(value, APP_TZ).toISOString()
}

/** ISO UTC → `<input type="datetime-local">` value in Tashkent time; null → "". */
export function toLocalInput(iso: string | null | undefined): string {
  if (!iso) return ''
  return dayjs(iso).tz(APP_TZ).format('YYYY-MM-DDTHH:mm')
}

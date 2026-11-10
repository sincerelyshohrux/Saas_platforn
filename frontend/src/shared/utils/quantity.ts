import i18n from '@/shared/i18n'

/** Quantities are decimal strings ("2.500"). Whole numbers only for piece-like units. */

export const UNITS = ['dona', 'quti', 'blok', 'pachka', 'kg', 'litr', 'metr'] as const
export type Unit = (typeof UNITS)[number]

const FRACTIONAL: ReadonlySet<Unit> = new Set<Unit>(['kg', 'litr', 'metr'])
const MAX_QUANTITY = 100_000

export function isFractionalUnit(unit: Unit): boolean {
  return FRACTIONAL.has(unit)
}

/** "2,5" (kg) → "2.5"; "3" (dona) → "3"; invalid → null. */
export function parseQuantityInput(raw: string, unit: Unit): string | null {
  const text = raw.replace(/\s/g, '').replace(',', '.')
  const pattern = isFractionalUnit(unit) ? /^(\d+)(?:\.(\d{1,3}))?$/ : /^(\d+)$/
  const match = pattern.exec(text)
  if (!match) return null
  const whole = match[1] ?? '0'
  const frac = (match[2] ?? '').replace(/0+$/, '')
  if (Number(whole) > MAX_QUANTITY || (Number(whole) === MAX_QUANTITY && frac !== '')) return null
  if (Number(whole) === 0 && frac === '') return null
  return frac ? `${Number(whole)}.${frac}` : String(Number(whole))
}

/** "2.500" + "kg" → "2,5 kg"; "3.000" + "dona" → "3 dona". */
export function formatQuantity(value: string, unit?: Unit | string): string {
  const [whole = '0', frac = ''] = value.split('.')
  const trimmed = frac.replace(/0+$/, '')
  const body = trimmed ? `${whole},${trimmed}` : whole
  if (!unit) return body
  // Unit codes are stored in Uzbek ("dona"); the label follows the UI language ("шт", "pcs").
  const label = (UNITS as readonly string[]).includes(unit) ? i18n.t(`units.${unit as Unit}`) : unit
  return `${body}\u00a0${label}`
}

/** "0.000" → false, "1.250" → true. Quantities are decimal strings; never compare them as money. */
export function isPositiveQuantity(value: string): boolean {
  return /^\d+(\.\d+)?$/.test(value) && /[1-9]/.test(value)
}

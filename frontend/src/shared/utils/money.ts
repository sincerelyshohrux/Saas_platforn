import i18n from '@/shared/i18n'

/**
 * Money helpers. The API sends money as decimal strings ("12500.00").
 * Never convert money to a float: arithmetic is done in integer tiyin (1 so'm = 100 tiyin).
 */

const MAX_TIYIN = 99_999_999_999_999 // DecimalField(14,2)

/** "12500.5" | "12500.50" | "-3.1" → integer tiyin. Throws on invalid input. */
export function toTiyin(value: string): number {
  const match = /^(-)?(\d+)(?:\.(\d{1,2}))?$/.exec(value.trim())
  if (!match) throw new Error(`Invalid money string: ${value}`)
  const [, sign, whole = '0', frac = ''] = match
  const tiyin = Number(whole) * 100 + Number(frac.padEnd(2, '0'))
  if (!Number.isSafeInteger(tiyin) || tiyin > MAX_TIYIN) throw new Error(`Money out of range: ${value}`)
  return sign && tiyin !== 0 ? -tiyin : tiyin
}

/** integer tiyin → API decimal string "12500.50". */
export function fromTiyin(tiyin: number): string {
  if (!Number.isSafeInteger(tiyin)) throw new Error(`Invalid tiyin: ${tiyin}`)
  const sign = tiyin < 0 ? '-' : ''
  const abs = Math.abs(tiyin)
  const whole = Math.floor(abs / 100)
  const frac = String(abs % 100).padStart(2, '0')
  return `${sign}${whole}.${frac}`
}

export function addMoney(...values: string[]): string {
  return fromTiyin(values.reduce((sum, v) => sum + toTiyin(v), 0))
}

export function subtractMoney(a: string, b: string): string {
  return fromTiyin(toTiyin(a) - toTiyin(b))
}

export function compareMoney(a: string, b: string): -1 | 0 | 1 {
  const diff = toTiyin(a) - toTiyin(b)
  return diff === 0 ? 0 : diff < 0 ? -1 : 1
}

/**
 * User input → API decimal string, or null if invalid. Mirrors backend `parse_money`:
 * - spaces and apostrophes are thousand separators ("12 500");
 * - with both "," and "." the LAST one is the decimal separator ("3.000,50", "3,000.50");
 * - one separator + 1–2 digits = tiyin ("12500,5"); + exactly 3 digits = thousands ("12.500" → 12500),
 *   because money never has 3 decimals; repeated separators are thousands ("1.250.000").
 */
export function parseMoneyInput(raw: string): string | null {
  const text = raw.replace(/[\s\u00a0\u202f']/g, '')
  if (!text || !/^[0-9.,]+$/.test(text)) return null
  let normalized: string
  const hasComma = text.includes(',')
  const hasDot = text.includes('.')
  if (hasComma && hasDot) {
    const decimalSep = text.lastIndexOf(',') > text.lastIndexOf('.') ? ',' : '.'
    const thousandSep = decimalSep === ',' ? '.' : ','
    const cut = text.lastIndexOf(decimalSep)
    const intPart = text.slice(0, cut)
    const frac = text.slice(cut + 1)
    if (intPart.includes(decimalSep)) return null
    const groups = intPart.split(thousandSep)
    if (!groups[0] || groups.slice(1).some((group) => group.length !== 3)) return null
    normalized = `${groups.join('')}.${frac}`
  } else if (hasComma || hasDot) {
    const parts = text.split(hasComma ? ',' : '.')
    if (parts.length > 2) {
      if (!parts[0] || parts.slice(1).some((part) => part.length !== 3)) return null
      normalized = parts.join('')
    } else {
      const [head = '', frac = ''] = parts
      if (frac.length === 3) {
        if (!head) return null
        normalized = head + frac
      } else {
        normalized = `${head || '0'}.${frac}`
      }
    }
  } else {
    normalized = text
  }
  const match = /^(\d+)(?:\.(\d{1,2}))?$/.exec(normalized)
  if (!match) return null
  const [, whole = '0', frac = ''] = match
  try {
    return fromTiyin(toTiyin(`${whole}.${frac.padEnd(2, '0')}`))
  } catch {
    return null
  }
}

function groupThousands(digits: string): string {
  return digits.replace(/\B(?=(\d{3})+(?!\d))/g, ' ')
}

/**
 * "12500.00" → "12 500 so'm", "12500.50" → "12 500,50 so'm".
 * Formats the decimal string directly (no float conversion).
 */
export function formatMoney(value: string | null | undefined, options: { currency?: boolean } = {}): string {
  if (value === null || value === undefined || value === '') return '—'
  const { currency = true } = options
  const normalized = fromTiyin(toTiyin(value))
  const negative = normalized.startsWith('-')
  const [whole = '0', frac = '00'] = normalized.replace('-', '').split('.')
  const body = groupThousands(whole) + (frac === '00' ? '' : `,${frac}`)
  return `${negative ? '−' : ''}${body}${currency ? `\u00a0${i18n.t('common.currency')}` : ''}`
}

/** Axis labels only: 1 250 000 → "1,3 mln" (never use for amounts the user reads as exact). */
export function formatCompact(value: number): string {
  const abs = Math.abs(value)
  const sign = value < 0 ? '−' : ''
  const units: Array<[number, string]> = [
    [1e9, i18n.t('common.billion_short')],
    [1e6, i18n.t('common.million_short')],
    [1e3, i18n.t('common.thousand_short')],
  ]
  for (const [size, label] of units) {
    if (abs >= size) {
      const scaled = abs / size
      const text = (
        scaled >= 10 ? Math.round(scaled).toString() : (Math.round(scaled * 10) / 10).toString()
      ).replace('.', ',')
      return `${sign}${text} ${label}`
    }
  }
  return `${sign}${Math.round(abs)}`
}

/** price × quantity → money string, rounded half up to tiyin (same as the backend `line_total`). */
export function multiplyMoney(price: string, quantity: string): string {
  const [whole = '0', frac = ''] = quantity.split('.')
  const milli = BigInt(whole) * 1000n + BigInt(frac.padEnd(3, '0').slice(0, 3) || '0')
  const product = BigInt(toTiyin(price)) * milli
  return fromTiyin(Number((product * 2n + 1000n) / 2000n))
}

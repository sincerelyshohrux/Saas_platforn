/** Uzbek phone numbers are stored as E.164: +998XXXXXXXXX (9 digits after the country code). */

export function normalizePhone(raw: string): string | null {
  let digits = raw.replace(/\D/g, '')
  if (digits.length === 9) digits = `998${digits}`
  if (digits.length === 12 && digits.startsWith('998')) return `+${digits}`
  return null
}

/** "+998901234567" → "+998 90 123 45 67" */
export function formatPhone(value: string | null | undefined): string {
  if (!value) return '—'
  const match = /^\+998(\d{2})(\d{3})(\d{2})(\d{2})$/.exec(value)
  if (!match) return value
  return `+998 ${match[1]} ${match[2]} ${match[3]} ${match[4]}`
}

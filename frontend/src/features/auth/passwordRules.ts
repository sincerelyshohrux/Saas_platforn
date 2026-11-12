/**
 * Mirror of the backend StrongPasswordValidator (backend/apps/accounts/validators.py).
 * The server stays authoritative; the client shows the checklist live and blocks submit until all pass.
 */

export const MIN_LENGTH = 10
const SPECIAL = `!@#$%^&*()_+-=[]{};':",.<>/?\\|\`~`

export type RuleKey =
  'length' | 'upper' | 'lower' | 'digit' | 'special' | 'no_repeat' | 'no_space' | 'no_name' | 'not_same'

export interface RuleResult {
  key: RuleKey
  ok: boolean
}

function normalized(value: string): string {
  return value.toLowerCase().replace(/[^a-z0-9]/g, '')
}

export function checkPassword(
  password: string,
  context: { username?: string; fullName?: string; oldPassword?: string } = {},
): RuleResult[] {
  const lowered = normalized(password)
  const nameParts = [context.username ?? '', ...(context.fullName ?? '').split(/\s+/)]
    .map(normalized)
    .filter((part) => part.length >= 3)

  return [
    { key: 'length', ok: password.length >= MIN_LENGTH },
    { key: 'upper', ok: /[A-Z]/.test(password) },
    { key: 'lower', ok: /[a-z]/.test(password) },
    { key: 'digit', ok: /\d/.test(password) },
    { key: 'special', ok: [...password].some((char) => SPECIAL.includes(char)) },
    { key: 'no_repeat', ok: password.length > 0 && !/(.)\1\1/.test(password) },
    { key: 'no_space', ok: password.length > 0 && !/\s/.test(password) },
    { key: 'no_name', ok: password.length > 0 && !nameParts.some((part) => lowered.includes(part)) },
    { key: 'not_same', ok: password.length > 0 && password !== (context.oldPassword ?? '') },
  ]
}

export function isStrong(results: readonly RuleResult[]): boolean {
  return results.every((rule) => rule.ok)
}

/** 0–4 meter value: share of passed rules. */
export function strengthScore(results: readonly RuleResult[]): number {
  const passed = results.filter((rule) => rule.ok).length
  if (passed === results.length) return 4
  // Never show the full green bar while a rule still fails (8 of 9 must not look "done").
  return Math.min(3, Math.floor((passed / results.length) * 4))
}

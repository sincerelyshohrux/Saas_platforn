import { describe, expect, it } from 'vitest'

import { checkPassword, isStrong, strengthScore } from './passwordRules'

const ctx = { username: 'baraka_admin', fullName: 'Aziz Karimov', oldPassword: 'Eski#Parol_2025' }

function failed(password: string) {
  return checkPassword(password, ctx)
    .filter((rule) => !rule.ok)
    .map((rule) => rule.key)
}

describe('checkPassword', () => {
  it.each(['Kuchli-Parol-2026', 'Zx9!qwerty7Lm', 'Savdo#Tizim_77'])('accepts %s', (password) => {
    expect(isStrong(checkPassword(password, ctx))).toBe(true)
  })

  it.each([
    ['Ab1!xyz', ['length']],
    ['kuchli-parol-2026', ['upper']],
    ['KUCHLI-PAROL-2026', ['lower']],
    ['Kuchli-Parol-Yangi', ['digit']],
    ['KuchliParol2026x', ['special']],
    ['Kuchli-Paaarol-2026', ['no_repeat']],
    ['Kuchli Parol-2026', ['no_space']],
    ['Baraka_admin-2026!', ['no_name']],
    ['Super-Aziz-2026x', ['no_name']],
    ['Eski#Parol_2025', ['not_same']],
  ])('%s fails %j', (password, expected) => {
    expect(failed(password)).toEqual(expected)
  })

  it('reports everything for an empty password', () => {
    expect(failed('')).toHaveLength(9)
    expect(strengthScore(checkPassword('', ctx))).toBe(0)
    expect(strengthScore(checkPassword('Kuchli-Parol-2026', ctx))).toBe(4)
    // Only the special character missing: amber, not the full green bar.
    expect(strengthScore(checkPassword('KuchliParol2026', ctx))).toBe(3)
  })
})

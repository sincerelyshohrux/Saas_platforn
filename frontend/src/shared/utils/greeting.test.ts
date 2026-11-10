import { describe, expect, it } from 'vitest'

import { dayjs } from './date'
import { greetingKey, longDate } from './greeting'

describe('greeting', () => {
  it.each([
    ['2026-11-09T01:00:00Z', 'greeting.morning'], // 06:00 Tashkent
    ['2026-11-09T07:00:00Z', 'greeting.day'], // 12:00
    ['2026-11-09T13:00:00Z', 'greeting.evening'], // 18:00
    ['2026-11-09T19:30:00Z', 'greeting.night'], // 00:30 next day
  ])('%s → %s', (iso, key) => {
    expect(greetingKey(dayjs(iso))).toBe(key)
  })

  it('formats the long date in Uzbek', () => {
    expect(longDate(dayjs('2026-11-09T07:00:00Z'), 'uz')).toBe('Dushanba, 9-noyabr')
    expect(longDate(dayjs('2026-11-09T19:30:00Z'), 'uz')).toBe('Seshanba, 10-noyabr')
    expect(longDate(dayjs('2026-11-09T07:00:00Z'), 'ru')).toBe('Понедельник, 9 ноября')
    expect(longDate(dayjs('2026-11-09T07:00:00Z'), 'en')).toBe('Monday, 9 November')
  })
})

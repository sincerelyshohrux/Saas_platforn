import i18n from '@/shared/i18n'

import { APP_TZ, dayjs } from './date'

type Lang = 'uz' | 'ru' | 'en'

const WEEKDAYS: Record<Lang, readonly string[]> = {
  uz: ['Yakshanba', 'Dushanba', 'Seshanba', 'Chorshanba', 'Payshanba', 'Juma', 'Shanba'],
  ru: ['Воскресенье', 'Понедельник', 'Вторник', 'Среда', 'Четверг', 'Пятница', 'Суббота'],
  en: ['Sunday', 'Monday', 'Tuesday', 'Wednesday', 'Thursday', 'Friday', 'Saturday'],
}

const MONTHS: Record<Lang, readonly string[]> = {
  uz: [
    'yanvar',
    'fevral',
    'mart',
    'aprel',
    'may',
    'iyun',
    'iyul',
    'avgust',
    'sentabr',
    'oktabr',
    'noyabr',
    'dekabr',
  ],
  ru: [
    'января',
    'февраля',
    'марта',
    'апреля',
    'мая',
    'июня',
    'июля',
    'августа',
    'сентября',
    'октября',
    'ноября',
    'декабря',
  ],
  en: [
    'January',
    'February',
    'March',
    'April',
    'May',
    'June',
    'July',
    'August',
    'September',
    'October',
    'November',
    'December',
  ],
}

export type GreetingKey = 'greeting.morning' | 'greeting.day' | 'greeting.evening' | 'greeting.night'

/** Time-of-day greeting in Tashkent time. */
export function greetingKey(now = dayjs()): GreetingKey {
  const hour = now.tz(APP_TZ).hour()
  if (hour >= 5 && hour < 11) return 'greeting.morning'
  if (hour >= 11 && hour < 17) return 'greeting.day'
  if (hour >= 17 && hour < 23) return 'greeting.evening'
  return 'greeting.night'
}

function lang(value: string | undefined): Lang {
  return value === 'ru' || value === 'en' ? value : 'uz'
}

/** "Dushanba, 9-noyabr" / "Понедельник, 9 ноября" / "Monday, 9 November" in Tashkent time. */
export function longDate(now = dayjs(), language: string = i18n.language): string {
  const local = now.tz(APP_TZ)
  const l = lang(language)
  const weekday = WEEKDAYS[l][local.day()]
  const month = MONTHS[l][local.month()]
  return l === 'uz' ? `${weekday}, ${local.date()}-${month}` : `${weekday}, ${local.date()} ${month}`
}

import i18n, { loadLanguage } from './index'

export const LANGUAGES = ['uz', 'ru', 'en'] as const
export type Language = (typeof LANGUAGES)[number]

export const LANGUAGE_LABELS: Record<Language, string> = { uz: "O'zbekcha", ru: 'Русский', en: 'English' }
export const LANGUAGE_SHORT: Record<Language, string> = { uz: 'UZ', ru: 'RU', en: 'EN' }

const STORAGE_KEY = 'lang'

export function isLanguage(value: unknown): value is Language {
  return typeof value === 'string' && (LANGUAGES as readonly string[]).includes(value)
}

export function storedLanguage(): Language {
  try {
    const value = localStorage.getItem(STORAGE_KEY)
    if (isLanguage(value)) return value
  } catch {
    // storage unavailable
  }
  return 'uz'
}

export function currentLanguage(): Language {
  return isLanguage(i18n.language) ? i18n.language : 'uz'
}

/** Switch the UI language (translations, <html lang>, remembered per browser). */
export async function applyLanguage(language: Language): Promise<void> {
  try {
    localStorage.setItem(STORAGE_KEY, language)
  } catch {
    // storage unavailable: still switch for this visit
  }
  document.documentElement.lang = language
  await loadLanguage(language)
  if (i18n.language !== language) await i18n.changeLanguage(language)
}

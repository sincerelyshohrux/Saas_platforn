import i18n from 'i18next'
import { initReactI18next } from 'react-i18next'

import en from './en.json'
import ru from './ru.json'
import uz from './uz.json'

export const defaultNS = 'translation'
export const resources = {
  uz: { translation: uz },
  ru: { translation: ru },
  en: { translation: en },
} as const

function initialLanguage(): 'uz' | 'ru' | 'en' {
  try {
    const stored = typeof localStorage !== 'undefined' ? localStorage.getItem('lang') : null
    if (stored === 'ru' || stored === 'en' || stored === 'uz') return stored
  } catch {
    // storage unavailable
  }
  return 'uz'
}

void i18n.use(initReactI18next).init({
  resources,
  lng: initialLanguage(),
  fallbackLng: 'uz',
  supportedLngs: ['uz', 'ru', 'en'],
  defaultNS,
  interpolation: { escapeValue: false },
  returnNull: false,
})

if (typeof document !== 'undefined') document.documentElement.lang = i18n.language

/** Translate an API error code, falling back to the server's detail message. */
export function errorMessage(code: string, detail?: string): string {
  const key = `errors.${code}`
  // Dynamic key: checked with exists() first, so the untyped lookup is safe.
  const translate = i18n.t.bind(i18n) as unknown as (k: string) => string
  return i18n.exists(key) ? translate(key) : detail || i18n.t('errors.unknown_error')
}

export default i18n

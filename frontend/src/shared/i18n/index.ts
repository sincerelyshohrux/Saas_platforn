import i18n from 'i18next'
import { initReactI18next } from 'react-i18next'

import uz from './uz.json'

export const defaultNS = 'translation'
// Uzbek ships with the app (default + fallback); Russian and English load only when chosen,
// so a first visit downloads one translation file instead of three.
export const resources = { uz: { translation: uz } } as const

const LOADERS = {
  ru: () => import('./ru.json'),
  en: () => import('./en.json'),
} as const

/** Make sure a language's translations are loaded (no-op for Uzbek or when already loaded). */
export async function loadLanguage(language: string): Promise<void> {
  if (!(language in LOADERS) || i18n.hasResourceBundle(language, defaultNS)) return
  const module = await LOADERS[language as keyof typeof LOADERS]()
  i18n.addResourceBundle(language, defaultNS, module.default, true, true)
}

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
  partialBundledLanguages: true,
})

/** Resolves once the starting language is loaded; the app renders after it (no flash of Uzbek). */
export const i18nReady: Promise<void> = loadLanguage(i18n.language)
  .then(() => i18n.changeLanguage(i18n.language))
  .then(() => undefined)
  .catch(() => undefined)

if (typeof document !== 'undefined') document.documentElement.lang = i18n.language

/** Translate an API error code, falling back to the server's detail message. */
export function errorMessage(code: string, detail?: string): string {
  const key = `errors.${code}`
  // Dynamic key: checked with exists() first, so the untyped lookup is safe.
  const translate = i18n.t.bind(i18n) as unknown as (k: string) => string
  return i18n.exists(key) ? translate(key) : detail || i18n.t('errors.unknown_error')
}

export default i18n

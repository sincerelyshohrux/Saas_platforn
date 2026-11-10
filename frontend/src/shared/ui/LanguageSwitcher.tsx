import { useTranslation } from 'react-i18next'

import { useAuthStore } from '@/features/auth/store'
import { api } from '@/shared/api/client'
import {
  applyLanguage,
  currentLanguage,
  LANGUAGE_LABELS,
  LANGUAGE_SHORT,
  LANGUAGES,
  type Language,
} from '@/shared/i18n/language'

import { Segmented } from './Segmented'

/** UZ / RU / EN switch. Signed-in users also get the choice saved to their profile (all devices). */
export function LanguageSwitcher() {
  const { t, i18n } = useTranslation()
  const status = useAuthStore((state) => state.status)
  const value = (LANGUAGES as readonly string[]).includes(i18n.language)
    ? (i18n.language as Language)
    : currentLanguage()

  async function change(language: Language) {
    await applyLanguage(language)
    if (status === 'authenticated') {
      try {
        await api.patch('/auth/me/', { language })
        useAuthStore.getState().patchUser({ language })
      } catch {
        // The UI already switched; the profile will sync next time.
      }
    }
  }

  return (
    <Segmented
      label={t('settings.language')}
      value={value}
      onChange={(language) => void change(language)}
      options={LANGUAGES.map((language) => ({
        value: language,
        label: LANGUAGE_SHORT[language],
        title: LANGUAGE_LABELS[language],
      }))}
    />
  )
}

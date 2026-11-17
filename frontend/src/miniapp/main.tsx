import '../index.css'

import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'

import { Providers } from '@/app/providers'
import i18n, { loadLanguage } from '@/shared/i18n'
import { isLanguage } from '@/shared/i18n/language'

import { App } from './App'

const app = window.Telegram?.WebApp

// Theme and language follow the Telegram client; outside Telegram, the system theme.
const dark = app?.initData
  ? app.colorScheme === 'dark'
  : window.matchMedia('(prefers-color-scheme: dark)').matches
document.documentElement.classList.toggle('dark', dark)
const language = app?.initDataUnsafe.user?.language_code?.slice(0, 2)
const ready = isLanguage(language)
  ? loadLanguage(language)
      .then(() => i18n.changeLanguage(language))
      .catch(() => undefined)
  : Promise.resolve()

if (app?.initData) {
  app.ready()
  app.expand()
  const surface = getComputedStyle(document.documentElement).getPropertyValue('--app-bg').trim()
  if (surface) {
    app.setHeaderColor?.(surface)
    app.setBackgroundColor?.(surface)
  }
  app.onEvent?.('themeChanged', () =>
    document.documentElement.classList.toggle('dark', app.colorScheme === 'dark'),
  )
}

void ready.finally(() => {
  document.documentElement.lang = i18n.language
  createRoot(document.getElementById('root')!).render(
    <StrictMode>
      <Providers>
        <App />
      </Providers>
    </StrictMode>,
  )
})

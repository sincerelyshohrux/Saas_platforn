import { useState } from 'react'
import { useTranslation } from 'react-i18next'

import { cn } from './cn'
import { IconMoon, IconSun } from './icons'

function readIsDark(): boolean {
  return document.documentElement.classList.contains('dark')
}

function applyTheme(dark: boolean) {
  document.documentElement.classList.toggle('dark', dark)
  try {
    localStorage.setItem('theme', dark ? 'dark' : 'light')
  } catch {
    // storage unavailable (private mode): the theme still applies for this visit
  }
}

/** Compact icon button (header / login). */
export function ThemeToggle() {
  const { t } = useTranslation()
  const [dark, setDark] = useState(readIsDark)
  return (
    <button
      type="button"
      onClick={() => {
        applyTheme(!dark)
        setDark(!dark)
      }}
      aria-label={t('theme.toggle')}
      aria-pressed={dark}
      title={dark ? t('theme.dark') : t('theme.light')}
      className="flex size-9 items-center justify-center rounded-xl border border-line bg-field text-muted transition hover:text-fg"
    >
      {dark ? <IconMoon /> : <IconSun />}
    </button>
  )
}

/** Labelled switch row (sidebar footer), like the "Dark mode" toggle in the reference design. */
export function ThemeSwitch() {
  const { t } = useTranslation()
  const [dark, setDark] = useState(readIsDark)
  return (
    <div className="flex items-center justify-between px-3 py-2 text-sm text-muted">
      <span className="inline-flex items-center gap-2">
        <IconMoon /> {t('theme.dark_mode')}
      </span>
      <button
        type="button"
        role="switch"
        aria-checked={dark}
        aria-label={t('theme.dark_mode')}
        onClick={() => {
          applyTheme(!dark)
          setDark(!dark)
        }}
        className={cn(
          'relative h-6 w-11 rounded-full transition-colors',
          dark ? 'bg-emerald-500' : 'bg-line-strong',
        )}
      >
        <span
          className={cn(
            'absolute top-0.5 left-0.5 size-5 rounded-full bg-white shadow transition-transform',
            dark && 'translate-x-5',
          )}
        />
      </button>
    </div>
  )
}

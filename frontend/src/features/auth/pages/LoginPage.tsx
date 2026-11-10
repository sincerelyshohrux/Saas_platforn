import { zodResolver } from '@hookform/resolvers/zod'
import { useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'
import { useForm } from 'react-hook-form'
import { useTranslation } from 'react-i18next'

import { Backdrop } from '@/shared/ui/Backdrop'
import { IconStore } from '@/shared/ui/icons'
import { useLocation, useNavigate } from 'react-router'
import { z } from 'zod'

import { homePathFor } from '@/app/homePath'
import { api } from '@/shared/api/client'
import { applyFieldErrors, toApiError } from '@/shared/api/errors'
import { currentLanguage } from '@/shared/i18n/language'
import { errorMessage } from '@/shared/i18n'
import { Alert } from '@/shared/ui/Alert'
import { Button } from '@/shared/ui/Button'
import { Input } from '@/shared/ui/Input'
import { LanguageSwitcher } from '@/shared/ui/LanguageSwitcher'
import { ThemeToggle } from '@/shared/ui/ThemeToggle'

import { login } from '../api'
import { useAuthStore } from '../store'

function schema(t: (key: 'auth.username_required' | 'auth.password_required') => string) {
  return z.object({
    username: z.string().trim().min(1, t('auth.username_required')),
    password: z.string().min(1, t('auth.password_required')),
  })
}
type FormValues = z.infer<ReturnType<typeof schema>>
const FIELDS = ['username', 'password'] as const

export default function LoginPage() {
  const { t } = useTranslation()
  const navigate = useNavigate()
  const location = useLocation()
  const queryClient = useQueryClient()
  const [formError, setFormError] = useState<string | null>(null)
  const [showPassword, setShowPassword] = useState(false)

  const {
    register,
    handleSubmit,
    setError,
    formState: { errors, isSubmitting },
  } = useForm<FormValues>({ resolver: zodResolver(schema(t)), defaultValues: { username: '', password: '' } })

  const onSubmit = handleSubmit(async (values) => {
    setFormError(null)
    try {
      // The language picked on the sign-in screen wins over the one saved in the profile.
      const chosenLanguage = currentLanguage()
      const { access, user } = await login(values.username, values.password)
      queryClient.clear()
      useAuthStore.getState().setSession(access, { ...user, language: chosenLanguage })
      if (user.language !== chosenLanguage) {
        void api.patch('/auth/me/', { language: chosenLanguage }).catch(() => undefined)
      }
      const home = homePathFor(user.role)
      // Return to the page that asked for login only if it belongs to this role's area
      // (after another user logged out on /admin, a shop admin must not land on /403).
      const from = (location.state as { from?: string } | null)?.from
      const target = user.must_change_password
        ? '/change-password'
        : from && (from === home || from.startsWith(`${home}/`))
          ? from
          : home
      await navigate(target, { replace: true })
    } catch (error) {
      const apiError = toApiError(error)
      const unmatched = applyFieldErrors(apiError, setError, FIELDS)
      if (apiError.code !== 'validation_error' || unmatched.length) {
        setFormError(unmatched[0] ?? errorMessage(apiError.code, apiError.message))
      }
    }
  })

  return (
    <main className="flex min-h-dvh flex-col items-center justify-center px-4 py-10">
      <Backdrop />
      <div className="absolute top-4 right-4 flex items-center gap-2">
        <LanguageSwitcher />
        <ThemeToggle />
      </div>
      <div className="w-full max-w-sm card p-6">
        <div className="flex items-center gap-2">
          <span className="flex size-9 items-center justify-center rounded-xl bg-gradient-to-br from-brand-400 to-brand-700 text-white shadow-[0_6px_16px_-6px_rgb(37_99_235/0.9)]">
            <IconStore size={18} />
          </span>
          <span className="text-sm font-semibold">{t('app.name')}</span>
        </div>
        <h1 className="mt-5 text-xl font-semibold">{t('auth.login_title')}</h1>
        <p className="mt-1 text-sm text-muted">{t('auth.login_subtitle')}</p>

        <form className="mt-6 flex flex-col gap-4" onSubmit={(event) => void onSubmit(event)} noValidate>
          {formError && <Alert tone="error">{formError}</Alert>}
          <Input
            label={t('auth.username')}
            autoComplete="username"
            autoCapitalize="none"
            spellCheck={false}
            autoFocus
            error={errors.username?.message}
            {...register('username')}
          />
          <div className="flex flex-col gap-1">
            <Input
              label={t('auth.password')}
              type={showPassword ? 'text' : 'password'}
              autoComplete="current-password"
              error={errors.password?.message}
              {...register('password')}
            />
            <button
              type="button"
              className="self-end text-xs font-medium text-brand-600 hover:underline dark:text-brand-100"
              onClick={() => setShowPassword((value) => !value)}
              aria-pressed={showPassword}
            >
              {showPassword ? t('auth.hide_password') : t('auth.show_password')}
            </button>
          </div>
          <Button type="submit" loading={isSubmitting} className="mt-2 w-full">
            {t('auth.submit')}
          </Button>
        </form>
      </div>
    </main>
  )
}

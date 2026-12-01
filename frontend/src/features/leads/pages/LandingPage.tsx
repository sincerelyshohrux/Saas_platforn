import { zodResolver } from '@hookform/resolvers/zod'
import { useMemo, useState, type ReactNode } from 'react'
import { useForm } from 'react-hook-form'
import { useTranslation } from 'react-i18next'
import { Link, useLocation } from 'react-router'

import { applyFieldErrors, toApiError } from '@/shared/api/errors'
import { errorMessage } from '@/shared/i18n'
import { currentLanguage } from '@/shared/i18n/language'
import { Alert } from '@/shared/ui/Alert'
import { Backdrop } from '@/shared/ui/Backdrop'
import { Button } from '@/shared/ui/Button'
import { cn } from '@/shared/ui/cn'
import {
  IconArrowRight,
  IconBox,
  IconChart,
  IconStore,
  IconTruck,
  IconWallet,
  IconSparkle,
} from '@/shared/ui/icons'
import { fieldClass, Input } from '@/shared/ui/Input'
import { LanguageSwitcher } from '@/shared/ui/LanguageSwitcher'
import { Select } from '@/shared/ui/Select'
import { ThemeToggle } from '@/shared/ui/ThemeToggle'

import { submitLead } from '../api'
import {
  EMPTY_LEAD_FORM,
  leadLanguage,
  leadSchema,
  leadSource,
  toLeadInput,
  type LeadForm,
} from '../leadSchema'
import { BUSINESS_TYPES } from '../types'

const FIELDS = ['name', 'phone', 'business_type', 'business_name', 'message'] as const
const FORM_ID = 'ariza'
const YEAR = new Date().getFullYear()

/** Public home page for visitors who are not signed in: what Karvon does, and the trial request form. */
export default function LandingPage() {
  const { t } = useTranslation()

  const features: Array<{ icon: ReactNode; title: string; text: string }> = [
    { icon: <IconStore />, title: t('landing.f_orders'), text: t('landing.f_orders_text') },
    { icon: <IconWallet />, title: t('landing.f_debts'), text: t('landing.f_debts_text') },
    { icon: <IconBox />, title: t('landing.f_stock'), text: t('landing.f_stock_text') },
    { icon: <IconTruck />, title: t('landing.f_agents'), text: t('landing.f_agents_text') },
    { icon: <IconSparkle />, title: t('landing.f_telegram'), text: t('landing.f_telegram_text') },
    { icon: <IconChart />, title: t('landing.f_analytics'), text: t('landing.f_analytics_text') },
  ]
  const steps = [
    [t('landing.step1'), t('landing.step1_text')],
    [t('landing.step2'), t('landing.step2_text')],
    [t('landing.step3'), t('landing.step3_text')],
  ] as const

  return (
    <div className="flex min-h-dvh flex-col">
      <Backdrop />
      <header className="mx-auto flex w-full max-w-6xl items-center justify-between gap-3 px-4 py-4 sm:px-6">
        <div className="flex items-center gap-2">
          <span className="flex size-9 items-center justify-center rounded-xl bg-gradient-to-br from-brand-400 to-brand-700 text-white shadow-[0_6px_16px_-6px_rgb(37_99_235/0.9)]">
            <IconStore size={18} />
          </span>
          <span className="text-base font-semibold">{t('app.name')}</span>
        </div>
        <div className="flex items-center gap-2">
          <LanguageSwitcher />
          <ThemeToggle />
          <Link
            to="/login"
            className="rounded-xl border border-line px-3 py-2 text-sm font-medium hover:bg-subtle"
            data-testid="landing-login"
          >
            {t('landing.login')}
          </Link>
        </div>
      </header>

      <main className="mx-auto flex w-full max-w-6xl flex-1 flex-col gap-16 px-4 pt-8 pb-16 sm:px-6 sm:pt-14">
        <section className="grid items-center gap-10 lg:grid-cols-[minmax(0,1fr)_420px]">
          <div className="flex flex-col gap-5">
            <p className="text-sm font-semibold tracking-wide text-brand-500 uppercase">
              {t('landing.hero_kicker')}
            </p>
            <h1 className="text-3xl leading-tight font-bold text-balance sm:text-5xl">
              {t('landing.hero_title')}
            </h1>
            <p className="max-w-2xl text-base text-muted sm:text-lg">{t('landing.hero_text')}</p>
            <div className="flex flex-wrap items-center gap-3">
              <a
                href={`#${FORM_ID}`}
                className="inline-flex h-11 items-center gap-2 rounded-xl bg-brand-600 px-5 text-sm font-semibold text-white shadow-sm hover:bg-brand-700"
              >
                {t('landing.cta')}
                <IconArrowRight size={16} />
              </a>
              <p className="text-sm text-muted">{t('landing.hero_note')}</p>
            </div>
          </div>
          <LeadFormCard />
        </section>

        <section className="flex flex-col gap-6">
          <h2 className="text-2xl font-semibold">{t('landing.features_title')}</h2>
          <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
            {features.map((feature) => (
              <article key={feature.title} className="card flex flex-col gap-2 p-5">
                <span className="flex size-10 items-center justify-center rounded-xl bg-brand-500/12 text-brand-600 dark:text-brand-300">
                  {feature.icon}
                </span>
                <h3 className="text-base font-semibold">{feature.title}</h3>
                <p className="text-sm text-muted">{feature.text}</p>
              </article>
            ))}
          </div>
        </section>

        <section className="flex flex-col gap-6">
          <h2 className="text-2xl font-semibold">{t('landing.steps_title')}</h2>
          <ol className="grid gap-4 sm:grid-cols-3">
            {steps.map(([title, text], index) => (
              <li key={title} className="card flex gap-4 p-5">
                <span className="flex size-9 shrink-0 items-center justify-center rounded-full bg-amber-500 text-sm font-bold text-white">
                  {index + 1}
                </span>
                <div>
                  <h3 className="font-semibold">{title}</h3>
                  <p className="mt-1 text-sm text-muted">{text}</p>
                </div>
              </li>
            ))}
          </ol>
        </section>
      </main>

      <footer className="border-t border-line">
        <div className="mx-auto flex w-full max-w-6xl flex-wrap items-center justify-between gap-2 px-4 py-6 text-sm text-muted sm:px-6">
          <span>
            © {YEAR} {t('landing.footer')}
          </span>
          <a
            href="https://instagram.com/karvon_tech"
            target="_blank"
            rel="noreferrer"
            className="hover:text-fg"
          >
            {t('landing.instagram')}
          </a>
        </div>
      </footer>
    </div>
  )
}

function LeadFormCard() {
  const { t } = useTranslation()
  const location = useLocation()
  const source = useMemo(() => leadSource(location.search), [location.search])
  const [done, setDone] = useState(false)
  const [formError, setFormError] = useState<string | null>(null)
  const {
    register,
    handleSubmit,
    reset,
    setError,
    formState: { errors, isSubmitting },
  } = useForm<LeadForm>({ resolver: zodResolver(leadSchema()), defaultValues: EMPTY_LEAD_FORM })

  const onSubmit = handleSubmit(async (values) => {
    setFormError(null)
    try {
      await submitLead(toLeadInput(leadSchema().parse(values), source, leadLanguage(currentLanguage())))
      reset(EMPTY_LEAD_FORM)
      setDone(true)
    } catch (error) {
      const apiError = toApiError(error)
      const unmatched = applyFieldErrors(apiError, setError, FIELDS)
      if (apiError.code !== 'validation_error' || unmatched.length) {
        setFormError(unmatched[0] ?? errorMessage(apiError.code, apiError.message))
      }
    }
  })

  const optional = (label: string) => `${label} (${t('landing.optional')})`

  return (
    <section id={FORM_ID} className="card scroll-mt-6 p-6" aria-labelledby="lead-form-title">
      {done ? (
        <div className="flex flex-col items-start gap-3 py-6" role="status" data-testid="lead-done">
          <span className="flex size-12 items-center justify-center rounded-full bg-emerald-500/15 text-2xl text-emerald-600">
            ✓
          </span>
          <h2 id="lead-form-title" className="text-xl font-semibold">
            {t('landing.done_title')}
          </h2>
          <p className="text-sm text-muted">{t('landing.done_text')}</p>
          <Button variant="secondary" onClick={() => setDone(false)}>
            {t('landing.done_again')}
          </Button>
        </div>
      ) : (
        <>
          <h2 id="lead-form-title" className="text-xl font-semibold">
            {t('landing.form_title')}
          </h2>
          <p className="mt-1 text-sm text-muted">{t('landing.form_text')}</p>
          <form
            className="mt-5 flex flex-col gap-4"
            onSubmit={(event) => void onSubmit(event)}
            noValidate
            data-testid="lead-form"
          >
            {formError && <Alert tone="error">{formError}</Alert>}
            <Input
              label={t('landing.name')}
              autoComplete="name"
              maxLength={120}
              error={errors.name?.message}
              {...register('name')}
            />
            <Input
              label={t('landing.phone')}
              type="tel"
              inputMode="tel"
              autoComplete="tel"
              placeholder={t('landing.phone_placeholder')}
              error={errors.phone?.message}
              {...register('phone')}
            />
            <Select
              label={t('landing.business')}
              placeholder={t('landing.business_placeholder')}
              options={BUSINESS_TYPES.map((value) => ({ value, label: t(`leads.business_${value}`) }))}
              error={errors.business_type?.message}
              {...register('business_type')}
            />
            <Input
              label={optional(t('landing.business_name'))}
              autoComplete="organization"
              maxLength={120}
              error={errors.business_name?.message}
              {...register('business_name')}
            />
            <div className="flex flex-col gap-1.5">
              <label htmlFor="lead-message" className="text-xs font-medium text-muted">
                {optional(t('landing.message'))}
              </label>
              <textarea
                id="lead-message"
                rows={3}
                maxLength={500}
                placeholder={t('landing.message_placeholder')}
                className={cn(fieldClass, 'h-auto border-line py-2')}
                {...register('message')}
              />
            </div>
            {/* Honeypot: off-screen and skipped by keyboards and screen readers; bots fill it in. */}
            <div aria-hidden="true" className="absolute -left-[9999px] size-px overflow-hidden">
              <label htmlFor="lead-website">Website</label>
              <input id="lead-website" tabIndex={-1} autoComplete="off" {...register('website')} />
            </div>
            <Button type="submit" loading={isSubmitting} className="w-full">
              {t('landing.submit')}
            </Button>
            <p className="text-xs text-faint">{t('landing.privacy')}</p>
          </form>
        </>
      )}
    </section>
  )
}

import { useTranslation } from 'react-i18next'

import { cn } from '@/shared/ui/cn'

import { strengthScore, type RuleResult } from '../passwordRules'

const BAR_TONES = ['bg-red-500', 'bg-red-500', 'bg-amber-500', 'bg-amber-400', 'bg-emerald-500']

/** Live strength meter + rule checklist (✓ / ✗) under the new-password field. */
export function PasswordChecklist({
  results,
  typed = false,
}: {
  results: readonly RuleResult[]
  typed?: boolean
}) {
  const { t } = useTranslation()
  const score = strengthScore(results)
  const allOk = results.every((rule) => rule.ok)

  return (
    <div className="flex flex-col gap-2" aria-live="polite">
      <div className="flex gap-1" aria-hidden="true">
        {Array.from({ length: 4 }, (_, index) => (
          <span
            key={index}
            className={cn(
              'h-1.5 flex-1 rounded-full transition-colors',
              index < score ? BAR_TONES[score] : 'bg-subtle',
            )}
          />
        ))}
      </div>
      <p
        className={cn('text-xs font-medium', allOk ? 'text-emerald-600 dark:text-emerald-400' : 'text-muted')}
      >
        {allOk ? t('password.strong') : t('password.requirements')}
      </p>
      <ul className="grid gap-1 text-xs sm:grid-cols-2">
        {results.map((rule) => (
          <li
            key={rule.key}
            className={cn(
              'flex items-start gap-1.5',
              rule.ok
                ? 'text-emerald-600 dark:text-emerald-400'
                : typed
                  ? 'text-red-500 dark:text-red-400'
                  : 'text-muted',
            )}
          >
            <span aria-hidden="true" className="w-3 shrink-0 font-bold">
              {rule.ok ? '✓' : typed ? '✗' : '•'}
            </span>
            <span>
              {t(`password.rule_${rule.key}`)}
              <span className="sr-only">
                {rule.ok ? ` — ${t('password.ok')}` : ` — ${t('password.missing')}`}
              </span>
            </span>
          </li>
        ))}
      </ul>
    </div>
  )
}

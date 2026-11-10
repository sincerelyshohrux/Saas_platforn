import { useTranslation } from 'react-i18next'

import { Badge } from '@/shared/ui/Badge'
import { formatQuantity, type Unit } from '@/shared/utils/quantity'

import type { BonusRule, BonusStatus } from '../types'
import { budgetPercent } from '../utils'

const STATUS_TONE: Record<BonusStatus, 'success' | 'neutral' | 'info' | 'warning' | 'danger'> = {
  active: 'success',
  inactive: 'neutral',
  scheduled: 'info',
  expired: 'neutral',
  exhausted: 'danger',
  archived: 'neutral',
}

export function RuleStatusBadge({ status }: { status: BonusStatus }) {
  const { t } = useTranslation()
  return (
    <Badge tone={STATUS_TONE[status]} dot>
      {t(`bonuses.status_${status}`)}
    </Badge>
  )
}

/** "10 dona → 1 dona" */
export function RuleCondition({ buy, bonus, unit }: { buy: string; bonus: string; unit: Unit | undefined }) {
  return (
    <span className="font-medium whitespace-nowrap tabular-nums">
      {formatQuantity(buy, unit)} <span className="text-faint">→</span>{' '}
      <span className="text-emerald-600 dark:text-emerald-400">+{formatQuantity(bonus, unit)}</span>
    </span>
  )
}

export function BudgetBar({ rule }: { rule: Pick<BonusRule, 'budget_total' | 'budget_used' | 'product'> }) {
  const { t } = useTranslation()
  const unit = rule.product?.unit
  const percent = budgetPercent(rule.budget_used, rule.budget_total)
  if (percent === null || rule.budget_total === null) {
    return (
      <span className="text-xs text-muted">
        {t('bonuses.budget_unlimited')} ·{' '}
        {t('bonuses.used', { value: formatQuantity(rule.budget_used, unit) })}
      </span>
    )
  }
  const tone = percent >= 100 ? 'bg-red-500' : percent >= 80 ? 'bg-amber-500' : 'bg-emerald-500'
  return (
    <div className="flex min-w-36 flex-col gap-1">
      <div
        className="h-1.5 overflow-hidden rounded-full bg-subtle"
        role="progressbar"
        aria-valuemin={0}
        aria-valuemax={100}
        aria-valuenow={percent}
        aria-label={t('bonuses.col_budget')}
      >
        <div className={`h-full rounded-full ${tone}`} style={{ width: `${percent}%` }} />
      </div>
      <span className="text-xs text-muted tabular-nums">
        {formatQuantity(rule.budget_used, unit)} / {formatQuantity(rule.budget_total, unit)}
      </span>
    </div>
  )
}

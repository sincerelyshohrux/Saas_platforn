import { useTranslation } from 'react-i18next'

import { Badge } from '@/shared/ui/Badge'
import { daysUntil, formatDate } from '@/shared/utils/date'

/** Payment due date of a debt: red when overdue, amber today or tomorrow, plain otherwise. */
export function DueDateBadge({ date }: { date: string | null | undefined }) {
  const { t } = useTranslation()
  if (!date) return <span className="text-faint">{t('debts.no_due_date')}</span>
  const days = daysUntil(date)
  if (days < 0) {
    return (
      <span className="inline-flex flex-col gap-0.5">
        <Badge tone="danger" dot>
          {t('debts.overdue_days', { count: -days })}
        </Badge>
        <span className="text-xs text-faint">{formatDate(date)}</span>
      </span>
    )
  }
  if (days <= 1) {
    return (
      <span className="inline-flex flex-col gap-0.5">
        <Badge tone="warning" dot>
          {days === 0 ? t('debts.due_today') : t('debts.due_tomorrow')}
        </Badge>
        <span className="text-xs text-faint">{formatDate(date)}</span>
      </span>
    )
  }
  return <span className="whitespace-nowrap text-muted">{formatDate(date)}</span>
}

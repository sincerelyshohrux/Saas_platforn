import { useTranslation } from 'react-i18next'

import { cn } from '@/shared/ui/cn'
import { compareMoney, formatMoney, subtractMoney } from '@/shared/utils/money'

/** Signed balance: debt (red), advance (green, shown as a positive amount), settled (muted). */
export function BalanceBadge({ balance, size = 'sm' }: { balance: string; size?: 'sm' | 'lg' }) {
  const { t } = useTranslation()
  const sign = compareMoney(balance, '0')
  const label = sign > 0 ? t('customers.debt') : sign < 0 ? t('customers.advance') : t('customers.settled')
  const amount = sign < 0 ? subtractMoney('0', balance) : balance
  return (
    <span className={cn('inline-flex flex-col', size === 'lg' ? 'gap-1' : 'gap-0.5')}>
      <span
        className={cn(
          'font-semibold whitespace-nowrap tabular-nums',
          size === 'lg' ? 'text-2xl sm:text-3xl' : 'text-sm',
          sign > 0 && 'text-red-600 dark:text-red-400',
          sign < 0 && 'text-emerald-600 dark:text-emerald-400',
          sign === 0 && 'text-muted',
        )}
      >
        {sign === 0 ? '—' : formatMoney(amount)}
      </span>
      <span className="text-[11px] tracking-wide text-faint uppercase">{label}</span>
    </span>
  )
}

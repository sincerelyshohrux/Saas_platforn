import { useTranslation } from 'react-i18next'

import { useMySubscription } from '@/features/admin/hooks'
import type { SubscriptionStatus } from '@/features/admin/types'
import { PayPanel } from '@/features/billing/components/PayPanel'
import { Alert } from '@/shared/ui/Alert'
import { Badge } from '@/shared/ui/Badge'
import { Panel } from '@/shared/ui/PageHeader'
import { Skeleton } from '@/shared/ui/Skeleton'
import { formatDate } from '@/shared/utils/date'
import { compareMoney, formatMoney } from '@/shared/utils/money'

const TONE: Record<SubscriptionStatus, 'success' | 'warning' | 'danger' | 'info'> = {
  active: 'success',
  expiring: 'warning',
  expired: 'danger',
  unlimited: 'info',
}

/** Shop admin: when the subscription ends, how much a longer payment saves, and payment history. */
export function SubscriptionPanel() {
  const { t } = useTranslation()
  const query = useMySubscription()
  const data = query.data
  const priced = data?.quotes.some((quote) => compareMoney(quote.list_price, '0') > 0) ?? false

  return (
    <Panel title={t('subscription.title')} subtitle={t('subscription.subtitle')}>
      <div className="flex flex-col gap-4 px-5 pb-5">
        {query.isError ? (
          <Alert tone="error">{t('common.load_error')}</Alert>
        ) : !data ? (
          <Skeleton className="h-32" />
        ) : (
          <>
            <div className="flex flex-wrap items-center gap-3">
              <Badge tone={TONE[data.status]} dot>
                {t(`shops.sub_${data.status}`)}
              </Badge>
              <p className="text-sm">
                {data.plan_expires_at
                  ? t('subscription.until', {
                      date: formatDate(data.plan_expires_at),
                      days: data.days_left ?? 0,
                    })
                  : t('shops.sub_unlimited')}
              </p>
            </div>

            {priced && data.status !== 'unlimited' && (
              <div className="grid grid-cols-2 gap-2 sm:grid-cols-4" data-testid="subscription-offers">
                {data.quotes.map((quote) => (
                  <div key={quote.period} className="rounded-xl border border-line p-3">
                    <p className="text-xs text-muted">{t(`shops.period_${quote.period}`)}</p>
                    <p className="mt-1 font-semibold tabular-nums">{formatMoney(quote.price)}</p>
                    {Number(quote.discount_percent) > 0 ? (
                      <p className="text-xs text-emerald-600 dark:text-emerald-400">
                        {t('subscription.save', {
                          percent: String(Number(quote.discount_percent)).replace('.', ','),
                          amount: formatMoney(quote.discount_amount),
                        })}
                      </p>
                    ) : (
                      <p className="text-xs text-faint">{t('subscription.per_month')}</p>
                    )}
                  </div>
                ))}
              </div>
            )}
            {priced && data.status !== 'unlimited' && <PayPanel quotes={data.quotes} />}

            {data.payments.length > 0 && (
              <div className="overflow-x-auto">
                <table className="w-full text-left text-sm">
                  <thead className="table-head">
                    <tr>
                      <th className="px-3 py-2">{t('subscription.paid_at')}</th>
                      <th className="px-3 py-2">{t('shops.sub_period')}</th>
                      <th className="px-3 py-2 text-right">{t('shops.sub_amount')}</th>
                      <th className="px-3 py-2">{t('subscription.valid_until')}</th>
                    </tr>
                  </thead>
                  <tbody className="divide-y divide-line">
                    {data.payments.map((payment) => (
                      <tr key={payment.id}>
                        <td className="px-3 py-2 whitespace-nowrap">{formatDate(payment.paid_at)}</td>
                        <td className="px-3 py-2">
                          {payment.plan === 'gift'
                            ? t('subscription.gift', { days: payment.gift_days ?? 0 })
                            : t(`shops.period_${payment.plan}`)}
                        </td>
                        <td className="px-3 py-2 text-right tabular-nums">
                          {formatMoney(payment.amount)}
                          {payment.discount_percent && Number(payment.discount_percent) > 0 && (
                            <span className="ml-1 text-xs text-emerald-600 dark:text-emerald-400">
                              −{String(Number(payment.discount_percent)).replace('.', ',')}%
                            </span>
                          )}
                        </td>
                        <td className="px-3 py-2 whitespace-nowrap text-muted">
                          {payment.period_end ? formatDate(payment.period_end) : t('shops.sub_unlimited')}
                        </td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
          </>
        )}
      </div>
    </Panel>
  )
}

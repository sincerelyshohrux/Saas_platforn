import { useQuery } from '@tanstack/react-query'
import { useTranslation } from 'react-i18next'

import { BalanceBadge } from '@/features/customers/components/BalanceBadge'
import { formatPhone } from '@/shared/utils/phone'

import { getMe, type TmaSession } from '../api'

export function MePage({ session }: { session: TmaSession }) {
  const { t } = useTranslation()
  // Balance changes as orders are delivered and paid: refresh it each time the tab opens.
  const me = useQuery({ queryKey: ['tma', 'me'], queryFn: getMe, initialData: session, staleTime: 0 })
  const { shop, customer } = me.data
  return (
    <div className="flex flex-col gap-3">
      <section className="card flex flex-col gap-1 p-4">
        <p className="text-xs text-muted">{t('tma.balance')}</p>
        <BalanceBadge balance={customer.balance} size="lg" />
        <p className="mt-1 text-xs text-faint">{t('tma.balance_hint')}</p>
      </section>
      <dl className="card flex flex-col gap-3 p-4 text-sm">
        <div>
          <dt className="text-xs text-muted">{t('tma.you')}</dt>
          <dd className="font-medium">{customer.name}</dd>
          {customer.phone && <dd className="text-muted">{formatPhone(customer.phone)}</dd>}
        </div>
        <div>
          <dt className="text-xs text-muted">{t('tma.shop')}</dt>
          <dd className="font-medium">{shop.name}</dd>
          {shop.phone && (
            <dd>
              <a className="text-brand-500" href={`tel:${shop.phone}`}>
                {formatPhone(shop.phone)}
              </a>
            </dd>
          )}
        </div>
      </dl>
    </div>
  )
}

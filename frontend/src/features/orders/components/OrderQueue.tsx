import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Link } from 'react-router'

import { Panel } from '@/shared/ui/PageHeader'
import { Skeleton } from '@/shared/ui/Skeleton'
import { formatDateTime } from '@/shared/utils/date'
import { formatMoney } from '@/shared/utils/money'

import { useOrders } from '../hooks'
import { OrderDetailModal } from './OrderDetailModal'

/** Dashboard panel: newest orders waiting for confirmation. */
export function OrderQueue() {
  const { t } = useTranslation()
  const query = useOrders({ page: 1, page_size: 6, status: 'new' })
  const [open, setOpen] = useState<string | null>(null)
  const rows = query.data?.results ?? []
  return (
    <Panel
      title={t('shop_home.orders_title')}
      subtitle={query.data ? t('orders.queue_count', { count: query.data.count }) : undefined}
      action={
        <Link to="/shop/orders?status=new" className="text-xs text-brand-600 hover:underline">
          {t('common.all')}
        </Link>
      }
    >
      <ul className="flex flex-col divide-y divide-line px-5 pb-4">
        {query.isPending ? (
          <Skeleton className="h-24" />
        ) : rows.length === 0 ? (
          <li className="py-6 text-center text-sm text-muted">{t('orders.queue_empty')}</li>
        ) : (
          rows.map((order) => (
            <li key={order.id}>
              <button
                type="button"
                className="flex w-full items-center justify-between gap-3 py-2 text-left text-sm hover:text-brand-600"
                onClick={() => setOpen(order.id)}
              >
                <span className="min-w-0">
                  <span className="font-semibold">#{order.number}</span> {order.customer.name}
                  <span className="block text-xs text-faint">{formatDateTime(order.created_at)}</span>
                </span>
                <span className="shrink-0 font-medium tabular-nums">{formatMoney(order.total)}</span>
              </button>
            </li>
          ))
        )}
      </ul>
      <OrderDetailModal orderId={open} onClose={() => setOpen(null)} />
    </Panel>
  )
}

import { useInfiniteQuery, useQuery } from '@tanstack/react-query'
import { useTranslation } from 'react-i18next'

import { Alert } from '@/shared/ui/Alert'
import { EmptyState } from '@/shared/ui/EmptyState'
import { IconLayers } from '@/shared/ui/icons'
import { Skeleton } from '@/shared/ui/Skeleton'
import { formatDateTime } from '@/shared/utils/date'
import { compareMoney, formatMoney } from '@/shared/utils/money'
import { formatQuantity } from '@/shared/utils/quantity'

import { getOrder, getOrders } from '../api'
import { OrderStatusBadge } from '../components'
import { useNav } from '../nav'

export function OrdersPage() {
  const { t } = useTranslation()
  const open = useNav((state) => state.open)
  const orders = useInfiniteQuery({
    queryKey: ['tma', 'orders'],
    queryFn: ({ pageParam }) => getOrders(pageParam),
    initialPageParam: 1,
    getNextPageParam: (last, pages) => (last.next ? pages.length + 1 : undefined),
  })
  const rows = orders.data?.pages.flatMap((page) => page.results) ?? []

  if (orders.isPending) return <Skeleton className="h-48" />
  if (rows.length === 0) return <EmptyState icon={<IconLayers />} title={t('tma.no_orders')} />

  return (
    <div className="flex flex-col gap-2">
      {rows.map((order) => (
        <button
          key={order.id}
          type="button"
          className="card flex items-center justify-between gap-3 p-3 text-left"
          onClick={() => open({ name: 'order', id: order.id })}
        >
          <span className="min-w-0">
            <span className="block text-sm font-semibold">#{order.number}</span>
            <span className="block text-xs text-faint">
              {formatDateTime(order.created_at)} · {t('tma.items_n', { count: order.items_count })}
            </span>
          </span>
          <span className="flex shrink-0 flex-col items-end gap-1">
            <span className="text-sm font-semibold tabular-nums">{formatMoney(order.total)}</span>
            <OrderStatusBadge status={order.status} />
          </span>
        </button>
      ))}
      {orders.hasNextPage && (
        <button
          type="button"
          className="h-10 rounded-xl border border-line text-sm text-muted"
          onClick={() => void orders.fetchNextPage()}
        >
          {t('tma.more')}
        </button>
      )}
    </div>
  )
}

export function OrderDetailPage({ id, justPlaced }: { id: string; justPlaced?: boolean }) {
  const { t } = useTranslation()
  const order = useQuery({ queryKey: ['tma', 'order', id], queryFn: () => getOrder(id) })
  if (!order.data) return <Skeleton className="h-64" />
  const data = order.data
  return (
    <div className="flex flex-col gap-3" data-testid="tma-order">
      {justPlaced && <Alert tone="success">{t('tma.placed', { number: data.number })}</Alert>}
      <div className="flex items-start justify-between gap-3">
        <div>
          <h1 className="text-lg font-semibold">#{data.number}</h1>
          <p className="text-xs text-faint">{formatDateTime(data.created_at)}</p>
        </div>
        <OrderStatusBadge status={data.status} />
      </div>
      <ul className="card divide-y divide-line">
        {data.items.map((item, index) => (
          <li key={index} className="flex items-start justify-between gap-3 px-3 py-2 text-sm">
            <span className="min-w-0">
              <span className="block">{item.product_name}</span>
              <span className="block text-xs text-faint">
                {formatQuantity(item.quantity, item.unit)}
                {item.is_bonus ? ` · ${t('tma.gift')}` : ` × ${formatMoney(item.unit_price)}`}
              </span>
            </span>
            <span className="shrink-0 tabular-nums">
              {item.is_bonus ? '0' : formatMoney(item.line_total)}
            </span>
          </li>
        ))}
      </ul>
      <dl className="card flex flex-col gap-2 p-3 text-sm">
        <div className="flex justify-between">
          <dt className="text-muted">{t('tma.total')}</dt>
          <dd className="font-semibold tabular-nums">{formatMoney(data.total, { currency: true })}</dd>
        </div>
        {compareMoney(data.paid_amount, '0') > 0 && (
          <div className="flex justify-between">
            <dt className="text-muted">{t('tma.paid')}</dt>
            <dd className="tabular-nums">{formatMoney(data.paid_amount)}</dd>
          </div>
        )}
        {data.address && (
          <div className="flex justify-between gap-3">
            <dt className="text-muted">{t('tma.address')}</dt>
            <dd className="text-right">{data.address}</dd>
          </div>
        )}
        {data.comment && (
          <div className="flex justify-between gap-3">
            <dt className="text-muted">{t('tma.comment')}</dt>
            <dd className="text-right">{data.comment}</dd>
          </div>
        )}
      </dl>
    </div>
  )
}

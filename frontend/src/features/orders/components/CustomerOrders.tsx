import { useState } from 'react'
import { useTranslation } from 'react-i18next'

import { EmptyState } from '@/shared/ui/EmptyState'
import { Pagination } from '@/shared/ui/Pagination'
import { Skeleton } from '@/shared/ui/Skeleton'
import { formatDateTime } from '@/shared/utils/date'
import { formatMoney } from '@/shared/utils/money'

import { useCustomerOrders } from '../hooks'
import { OrderDetailModal } from './OrderDetailModal'
import { OrderStatusBadge } from './OrderStatusBadge'

export function CustomerOrders({ customerId }: { customerId: string }) {
  const { t } = useTranslation()
  const [page, setPage] = useState(1)
  const [open, setOpen] = useState<string | null>(null)
  const query = useCustomerOrders(customerId, page, true)
  const rows = query.data?.results ?? []
  if (query.isPending) return <Skeleton className="m-5 h-32" />
  if (rows.length === 0) return <EmptyState title={t('orders.customer_none_orders')} />
  return (
    <>
      <div className="overflow-x-auto">
        <table className="w-full min-w-[560px] text-left text-sm">
          <thead className="table-head">
            <tr>
              <th className="px-5 py-3">№</th>
              <th className="px-5 py-3 text-right">{t('orders.total')}</th>
              <th className="px-5 py-3 text-right">{t('orders.this_debt')}</th>
              <th className="px-5 py-3">{t('orders.status')}</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-line">
            {rows.map((order) => (
              <tr key={order.id} className="table-row cursor-pointer" onClick={() => setOpen(order.id)}>
                <td className="px-5 py-3">
                  <span className="font-semibold">#{order.number}</span>
                  <span className="block text-xs text-faint">{formatDateTime(order.created_at)}</span>
                </td>
                <td className="px-5 py-3 text-right tabular-nums">{formatMoney(order.total)}</td>
                <td className="px-5 py-3 text-right tabular-nums">{formatMoney(order.debt_amount)}</td>
                <td className="px-5 py-3">
                  <OrderStatusBadge status={order.status} />
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {query.data && (
        <div className="border-t border-line px-3">
          <Pagination page={page} pageSize={10} count={query.data.count} onPageChange={setPage} />
        </div>
      )}
      <OrderDetailModal orderId={open} onClose={() => setOpen(null)} />
    </>
  )
}

import { useEffect, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Link, useLocation, useSearchParams } from 'react-router'

import { useAuthStore } from '@/features/auth/store'
import { useDebounce } from '@/shared/hooks/useDebounce'
import { Alert } from '@/shared/ui/Alert'
import { Button } from '@/shared/ui/Button'
import { EmptyState } from '@/shared/ui/EmptyState'
import { IconPlus, IconWallet } from '@/shared/ui/icons'
import { Input } from '@/shared/ui/Input'
import { PageHeader } from '@/shared/ui/PageHeader'
import { Pagination } from '@/shared/ui/Pagination'
import { Select } from '@/shared/ui/Select'
import { Skeleton } from '@/shared/ui/Skeleton'
import { formatDateTime } from '@/shared/utils/date'
import { compareMoney, formatMoney } from '@/shared/utils/money'

import { OfflineDrafts } from '../components/OfflineDrafts'
import { OrderDetailModal } from '../components/OrderDetailModal'
import { OrderStatusBadge } from '../components/OrderStatusBadge'
import { useOrders } from '../hooks'
import { ORDER_STATUSES, type OrderStatus } from '../types'

const PAGE_SIZE = 25

export default function OrdersPage() {
  const { t } = useTranslation()
  const location = useLocation()
  const readOnly = useAuthStore((state) => Boolean(state.user?.subscription_read_only))
  const [params, setParams] = useSearchParams()
  const [text, setText] = useState(params.get('search') ?? '')
  const search = useDebounce(text.trim(), 300)
  const page = Math.max(1, Number(params.get('page')) || 1)
  const status = ORDER_STATUSES.find((value) => value === params.get('status'))
  const dateFrom = params.get('date_from') ?? ''
  const dateTo = params.get('date_to') ?? ''
  const openId = params.get('order') ?? (location.state as { open?: string } | null)?.open ?? null
  const orders = useOrders({
    page,
    page_size: PAGE_SIZE,
    status,
    search: search || undefined,
    date_from: dateFrom || undefined,
    date_to: dateTo || undefined,
  })
  const rows = orders.data?.results ?? []

  function update(patch: Record<string, string | undefined>, resetPage = true) {
    setParams(
      (prev) => {
        const next = new URLSearchParams(prev)
        for (const [key, value] of Object.entries(patch)) {
          if (value) next.set(key, value)
          else next.delete(key)
        }
        if (resetPage) next.delete('page')
        return next
      },
      { replace: true },
    )
  }

  useEffect(() => {
    if ((params.get('search') ?? '') !== search) update({ search: search || undefined })
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [search])

  return (
    <div className="flex flex-col gap-6">
      <PageHeader
        title={t('orders.title')}
        subtitle={t('orders.subtitle')}
        actions={
          !readOnly && (
            <Link to="/shop/orders/new">
              <Button>
                <IconPlus size={16} />
                {t('orders.new')}
              </Button>
            </Link>
          )
        }
      />

      <OfflineDrafts />

      <section className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
        <Input
          type="search"
          label={t('common.search')}
          placeholder={t('orders.search_placeholder')}
          value={text}
          onChange={(event) => setText(event.target.value)}
        />
        <Select
          label={t('orders.status')}
          placeholder={t('common.all')}
          options={ORDER_STATUSES.map((value) => ({ value, label: t(`orders.status_${value}`) }))}
          value={status ?? ''}
          onChange={(event) => update({ status: (event.target.value as OrderStatus) || undefined })}
        />
        <Input
          type="date"
          label={t('bonuses.date_from')}
          value={dateFrom}
          onChange={(event) => update({ date_from: event.target.value || undefined })}
        />
        <Input
          type="date"
          label={t('bonuses.date_to')}
          value={dateTo}
          onChange={(event) => update({ date_to: event.target.value || undefined })}
        />
      </section>

      <section className="card overflow-hidden">
        {orders.isError ? (
          <div className="p-4">
            <Alert tone="error">{t('common.load_error')}</Alert>
          </div>
        ) : !orders.isPending && rows.length === 0 ? (
          <EmptyState title={t('orders.empty')} text={t('orders.empty_hint')} icon={<IconWallet />} />
        ) : (
          <>
            <div className="overflow-x-auto">
              <table className="w-full min-w-[820px] text-left text-sm">
                <thead className="table-head">
                  <tr>
                    <th className="px-4 py-3">№</th>
                    <th className="px-4 py-3">{t('orders.customer')}</th>
                    <th className="px-4 py-3 text-right">{t('orders.total')}</th>
                    <th className="px-4 py-3 text-right">{t('orders.paid')}</th>
                    <th className="px-4 py-3 text-right">{t('orders.this_debt')}</th>
                    <th className="px-4 py-3">{t('orders.status')}</th>
                    <th className="px-4 py-3">{t('orders.author')}</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-line">
                  {orders.isPending
                    ? Array.from({ length: 6 }, (_, row) => (
                        <tr key={row}>
                          {Array.from({ length: 7 }, (__, cell) => (
                            <td key={cell} className="px-4 py-3">
                              <Skeleton className="h-6" />
                            </td>
                          ))}
                        </tr>
                      ))
                    : rows.map((order) => (
                        <tr
                          key={order.id}
                          className="table-row cursor-pointer"
                          onClick={() => update({ order: order.id }, false)}
                        >
                          <td className="px-4 py-3">
                            <p className="font-semibold">#{order.number}</p>
                            <p className="text-xs text-faint">{formatDateTime(order.created_at)}</p>
                          </td>
                          <td className="px-4 py-3">{order.customer.name}</td>
                          <td className="px-4 py-3 text-right font-medium whitespace-nowrap tabular-nums">
                            {formatMoney(order.total)}
                          </td>
                          <td className="px-4 py-3 text-right whitespace-nowrap text-muted tabular-nums">
                            {formatMoney(order.paid_amount)}
                          </td>
                          <td
                            className={`px-4 py-3 text-right whitespace-nowrap tabular-nums ${compareMoney(order.debt_amount, '0') > 0 ? 'text-red-600 dark:text-red-400' : 'text-muted'}`}
                          >
                            {formatMoney(order.debt_amount)}
                          </td>
                          <td className="px-4 py-3">
                            <OrderStatusBadge status={order.status} />
                          </td>
                          <td className="px-4 py-3 text-xs text-muted">
                            {order.created_by.name}
                            <br />
                            {t(`orders.source_${order.source}`)}
                          </td>
                        </tr>
                      ))}
                </tbody>
              </table>
            </div>
            {orders.data && (
              <div className="border-t border-line px-3">
                <Pagination
                  page={page}
                  pageSize={PAGE_SIZE}
                  count={orders.data.count}
                  onPageChange={(next) => update({ page: String(next) }, false)}
                />
              </div>
            )}
          </>
        )}
      </section>

      <OrderDetailModal
        orderId={openId}
        onClose={() => {
          update({ order: undefined }, false)
          if (location.state) window.history.replaceState({}, '')
        }}
      />
    </div>
  )
}

import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { useNavigate } from 'react-router'

import { useAuthStore } from '@/features/auth/store'
import { toApiError } from '@/shared/api/errors'
import { errorMessage } from '@/shared/i18n'
import { Alert } from '@/shared/ui/Alert'
import { Badge } from '@/shared/ui/Badge'
import { Button } from '@/shared/ui/Button'
import { ConfirmDialog } from '@/shared/ui/ConfirmDialog'
import { Modal } from '@/shared/ui/Modal'
import { Skeleton } from '@/shared/ui/Skeleton'
import { formatDateTime } from '@/shared/utils/date'
import { openBlobInNewTab } from '@/shared/utils/download'
import { compareMoney, formatMoney, subtractMoney } from '@/shared/utils/money'
import { formatPhone } from '@/shared/utils/phone'
import { formatQuantity, isPositiveQuantity } from '@/shared/utils/quantity'

import { getReceipt } from '../api'
import { useOrder, useOrderStatus } from '../hooks'
import type { OrderStatus } from '../types'
import { OrderStatusBadge } from './OrderStatusBadge'
import { ReturnModal } from './ReturnModal'

export function OrderDetailModal({ orderId, onClose }: { orderId: string | null; onClose: () => void }) {
  return orderId ? <OrderDetail key={orderId} orderId={orderId} onClose={onClose} /> : null
}

function OrderDetail({ orderId, onClose }: { orderId: string; onClose: () => void }) {
  const { t } = useTranslation()
  const navigate = useNavigate()
  const user = useAuthStore((state) => state.user)
  const readOnly = Boolean(user?.subscription_read_only)
  const isAdmin = user?.role === 'SHOP_ADMIN'
  const query = useOrder(orderId)
  const statusMutation = useOrderStatus()
  const [confirmCancel, setConfirmCancel] = useState(false)
  const [returning, setReturning] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const order = query.data

  async function setStatus(status: OrderStatus) {
    setError(null)
    try {
      await statusMutation.mutateAsync({ id: orderId, status })
      setConfirmCancel(false)
    } catch (err) {
      const apiError = toApiError(err)
      setError(errorMessage(apiError.code, apiError.message))
    }
  }

  if (returning && order) return <ReturnModal order={order} onClose={() => setReturning(false)} />

  const canEdit =
    order && !readOnly && order.status === 'new' && (isAdmin || order.created_by.id === user?.id)
  const footer = order && (
    <div className="flex w-full flex-wrap justify-between gap-2">
      <Button variant="secondary" onClick={() => void openBlobInNewTab(() => getReceipt(order.id))}>
        {t('orders.receipt')}
      </Button>
      <div className="flex flex-wrap gap-2">
        {canEdit && (
          <Button variant="secondary" onClick={() => navigate(`/shop/orders/${order.id}/edit`)}>
            {t('orders.edit')}
          </Button>
        )}
        {isAdmin && !readOnly && (order.status === 'new' || order.status === 'confirmed') && (
          <Button
            variant="ghost"
            className="text-red-600 dark:text-red-400"
            onClick={() => setConfirmCancel(true)}
          >
            {t('orders.cancel_order')}
          </Button>
        )}
        {isAdmin && !readOnly && order.status === 'delivered' && (
          <Button variant="secondary" onClick={() => setReturning(true)}>
            {t('orders.return')}
          </Button>
        )}
        {isAdmin && !readOnly && order.status === 'new' && (
          <Button loading={statusMutation.isPending} onClick={() => void setStatus('confirmed')}>
            {t('orders.confirm')}
          </Button>
        )}
        {isAdmin && !readOnly && order.status === 'confirmed' && (
          <Button loading={statusMutation.isPending} onClick={() => void setStatus('delivered')}>
            {t('orders.mark_delivered')}
          </Button>
        )}
      </div>
    </div>
  )

  return (
    <>
      <Modal
        open
        size="lg"
        title={order ? t('orders.detail_title', { number: order.number }) : t('common.loading')}
        onClose={onClose}
        footer={footer}
      >
        {query.isError ? (
          <Alert tone="error">{t('common.load_error')}</Alert>
        ) : !order ? (
          <Skeleton className="h-64" />
        ) : (
          <div className="flex flex-col gap-4 text-sm" data-testid="order-detail">
            {error && <Alert tone="error">{error}</Alert>}
            <div className="flex flex-wrap items-start justify-between gap-3">
              <div>
                <p className="font-semibold">{order.customer.name}</p>
                <p className="text-xs text-faint">{formatPhone(order.customer.phone || null)}</p>
              </div>
              <div className="text-right">
                <OrderStatusBadge status={order.status} />
                <p className="mt-1 text-xs text-faint">
                  {formatDateTime(order.created_at)} · {order.created_by.name} ·{' '}
                  {t(`orders.source_${order.source}`)}
                </p>
              </div>
            </div>

            <div className="overflow-x-auto rounded-xl border border-line">
              <table className="w-full text-left">
                <thead className="table-head">
                  <tr>
                    <th className="px-3 py-2">{t('products.col_product')}</th>
                    <th className="px-3 py-2 text-right">{t('orders.quantity')}</th>
                    <th className="px-3 py-2 text-right">{t('products.price')}</th>
                    <th className="px-3 py-2 text-right">{t('orders.sum')}</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-line">
                  {order.items.map((item) => (
                    <tr key={item.id}>
                      <td className="px-3 py-2">
                        <p className="font-medium">
                          {item.product_name}{' '}
                          {item.is_bonus && <Badge tone="success">{t('orders.bonus')}</Badge>}
                        </p>
                        <p className="text-xs text-faint">
                          {item.product_code}
                          {isPositiveQuantity(item.returned_quantity) &&
                            ` · ${t('orders.returned', { value: formatQuantity(item.returned_quantity, item.unit) })}`}
                          {isPositiveQuantity(item.charged_quantity) &&
                            ` · ${t('orders.charged', { value: formatQuantity(item.charged_quantity, item.unit) })}`}
                        </p>
                      </td>
                      <td className="px-3 py-2 text-right whitespace-nowrap tabular-nums">
                        {formatQuantity(item.quantity, item.unit)}
                      </td>
                      <td className="px-3 py-2 text-right whitespace-nowrap tabular-nums">
                        {item.is_bonus ? '—' : formatMoney(item.unit_price)}
                      </td>
                      <td className="px-3 py-2 text-right whitespace-nowrap tabular-nums">
                        {item.is_bonus ? '0' : formatMoney(item.line_total)}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>

            <dl className="grid grid-cols-2 gap-x-4 gap-y-1 rounded-xl bg-subtle p-3">
              <dt className="font-semibold">{t('orders.total')}</dt>
              <dd className="text-right font-semibold tabular-nums">{formatMoney(order.total)}</dd>
              <dt className="text-muted">{t('orders.paid')}</dt>
              <dd className="text-right tabular-nums">{formatMoney(order.paid_amount)}</dd>
              <dt className="text-muted">{t('orders.this_debt')}</dt>
              <dd className="text-right tabular-nums">{formatMoney(order.debt_amount)}</dd>
              <dt className="text-muted">{t('orders.previous_balance')}</dt>
              <dd className="text-right tabular-nums">{formatMoney(order.previous_balance)}</dd>
              <dt className="text-muted">
                {compareMoney(order.new_balance, '0') < 0 ? t('orders.advance') : t('orders.new_balance')}
              </dt>
              <dd className="text-right tabular-nums">
                {formatMoney(
                  compareMoney(order.new_balance, '0') < 0
                    ? subtractMoney('0', order.new_balance)
                    : order.new_balance,
                )}
              </dd>
              {order.customer_balance !== null && (
                <>
                  <dt className="text-muted">{t('orders.current_balance')}</dt>
                  <dd className="text-right tabular-nums">
                    {compareMoney(order.customer_balance, '0') < 0
                      ? `${t('orders.advance')}: ${formatMoney(subtractMoney('0', order.customer_balance))}`
                      : formatMoney(order.customer_balance)}
                  </dd>
                </>
              )}
            </dl>

            {order.comment && (
              <p className="rounded-xl border border-line p-3 text-muted">
                {t('orders.comment')}: {order.comment}
              </p>
            )}
            {order.returns.length > 0 && (
              <section>
                <h3 className="mb-1 font-semibold">{t('orders.returns')}</h3>
                <ul className="flex flex-col gap-1">
                  {order.returns.map((row) => (
                    <li key={row.id} className="flex justify-between gap-2 text-xs">
                      <span>
                        {t('orders.return_n', { number: row.number })} · {formatDateTime(row.created_at)}
                        {row.reason && ` · ${row.reason}`}
                      </span>
                      <span className="tabular-nums">
                        −{formatMoney(subtractMoney(row.total_value, row.charged_bonus_value))}
                      </span>
                    </li>
                  ))}
                </ul>
              </section>
            )}
          </div>
        )}
      </Modal>
      <ConfirmDialog
        open={confirmCancel}
        title={t('orders.cancel_title')}
        tone="danger"
        confirmLabel={t('orders.cancel_order')}
        pending={statusMutation.isPending}
        onConfirm={() => void setStatus('cancelled')}
        onClose={() => setConfirmCancel(false)}
      >
        {t('orders.cancel_text')}
      </ConfirmDialog>
    </>
  )
}

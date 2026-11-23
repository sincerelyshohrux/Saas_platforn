import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Link, useParams } from 'react-router'

import { useAuthStore } from '@/features/auth/store'
import { toApiError } from '@/shared/api/errors'
import { Alert } from '@/shared/ui/Alert'
import { Badge } from '@/shared/ui/Badge'
import { Button } from '@/shared/ui/Button'
import { cn } from '@/shared/ui/cn'
import { EmptyState } from '@/shared/ui/EmptyState'
import { IconArrowRight, IconHistory, IconWallet } from '@/shared/ui/icons'
import { PageHeader, Panel } from '@/shared/ui/PageHeader'
import { Segmented } from '@/shared/ui/Segmented'
import { Skeleton } from '@/shared/ui/Skeleton'
import { StatCard } from '@/shared/ui/StatCard'
import { formatDate, formatDateTime } from '@/shared/utils/date'
import { compareMoney, formatMoney } from '@/shared/utils/money'
import { formatPhone } from '@/shared/utils/phone'

import { CustomerOrders } from '@/features/orders/components/CustomerOrders'
import { CustomerTelegramCard } from '@/features/telegram/components/CustomerTelegramCard'

import { BalanceBadge } from '../components/BalanceBadge'
import { DueDateBadge } from '../components/DueDateBadge'
import { CustomerFormModal } from '../components/CustomerFormModal'
import { DebtEntryModal, type DebtTarget } from '../components/DebtEntryModal'
import { useCustomer, useCustomerSummary, useDebtEntries } from '../hooks'
import type { Customer, DebtKind, ManualEntryType } from '../types'

const KIND_TONE: Record<DebtKind, 'danger' | 'success' | 'info' | 'warning' | 'neutral'> = {
  SALE: 'info',
  MANUAL_DEBT: 'danger',
  REFUND: 'warning',
  PAYMENT: 'success',
  MANUAL_PAYMENT: 'success',
  SALE_REVERSAL: 'neutral',
  RETURN: 'neutral',
}

function Ledger({ customer }: { customer: Customer }) {
  const { t } = useTranslation()
  const ledger = useDebtEntries(customer.id, true)
  const rows = ledger.data?.pages.flatMap((page) => page.results) ?? []

  if (ledger.isPending) {
    return (
      <div className="flex flex-col gap-3 p-5">
        {Array.from({ length: 4 }, (_, index) => (
          <Skeleton key={index} className="h-10" />
        ))}
      </div>
    )
  }
  if (rows.length === 0) return <EmptyState title={t('customers.ledger_empty')} icon={<IconHistory />} />

  return (
    <div className="overflow-x-auto">
      <table className="w-full min-w-[640px] text-left text-sm">
        <thead className="table-head">
          <tr>
            <th scope="col" className="px-5 py-3">
              {t('stock.date')}
            </th>
            <th scope="col" className="px-5 py-3">
              {t('stock.kind')}
            </th>
            <th scope="col" className="px-5 py-3 text-right">
              {t('customers.amount')}
            </th>
            <th scope="col" className="px-5 py-3 text-right">
              {t('customers.balance_after')}
            </th>
            <th scope="col" className="px-5 py-3">
              {t('stock.note')}
            </th>
          </tr>
        </thead>
        <tbody className="divide-y divide-line">
          {rows.map((entry) => {
            const debit = compareMoney(entry.amount, '0') > 0
            return (
              <tr key={entry.id} className="table-row">
                <td className="px-5 py-3 whitespace-nowrap text-muted">{formatDateTime(entry.created_at)}</td>
                <td className="px-5 py-3">
                  <Badge tone={KIND_TONE[entry.kind]}>{t(`debt_kinds.${entry.kind}`)}</Badge>
                </td>
                <td
                  className={cn(
                    'px-5 py-3 text-right font-semibold whitespace-nowrap tabular-nums',
                    debit ? 'text-red-600 dark:text-red-400' : 'text-emerald-600 dark:text-emerald-400',
                  )}
                >
                  {debit ? '+' : '−'}
                  {formatMoney(entry.amount.replace('-', ''))}
                </td>
                <td className="px-5 py-3 text-right whitespace-nowrap tabular-nums">
                  {formatMoney(entry.balance_after)}
                </td>
                <td className="max-w-72 px-5 py-3">
                  <p className="truncate" title={entry.note}>
                    {entry.note || '—'}
                  </p>
                  <p className="text-xs text-faint">{entry.created_by_name ?? ''}</p>
                </td>
              </tr>
            )
          })}
        </tbody>
      </table>
      {ledger.hasNextPage && (
        <div className="flex justify-center border-t border-line p-3">
          <Button
            variant="secondary"
            size="sm"
            loading={ledger.isFetchingNextPage}
            onClick={() => void ledger.fetchNextPage()}
          >
            {t('stock.load_more')}
          </Button>
        </div>
      )}
    </div>
  )
}

export default function CustomerDetailPage() {
  const { t } = useTranslation()
  const { customerId = '' } = useParams()
  const isAdmin = useAuthStore((state) => state.user?.role === 'SHOP_ADMIN')
  const readOnly = useAuthStore((state) => Boolean(state.user?.subscription_read_only))
  const customer = useCustomer(customerId)
  const summary = useCustomerSummary(customerId, isAdmin)
  const [tab, setTab] = useState<'ledger' | 'orders'>('ledger')
  const [editing, setEditing] = useState(false)
  const [entry, setEntry] = useState<{ target: DebtTarget; type: ManualEntryType } | null>(null)

  if (customer.isPending) {
    return (
      <div className="flex flex-col gap-4">
        <Skeleton className="h-12 w-72" />
        <Skeleton className="h-40" />
      </div>
    )
  }
  if (customer.isError) {
    const notFound = toApiError(customer.error).status === 404
    return <Alert tone="error">{notFound ? t('errors.not_found') : t('common.load_error')}</Alert>
  }

  const data = customer.data
  const balance = data.balance ?? '0.00'
  const target: DebtTarget = { id: data.id, name: data.name, balance }
  const hasAdvance = compareMoney(balance, '0') < 0
  const mapLink =
    data.latitude && data.longitude
      ? `https://www.google.com/maps/search/?api=1&query=${data.latitude},${data.longitude}`
      : null

  return (
    <div className="flex flex-col gap-6">
      <div>
        <Link to="/shop/customers" className="text-xs text-muted hover:text-fg">
          ← {t('customers.title')}
        </Link>
      </div>
      <PageHeader
        title={data.name}
        subtitle={[formatPhone(data.phone || null), data.region ? t(`regions.${data.region}`) : '']
          .filter((part) => part && part !== '—')
          .join(' · ')}
        actions={
          isAdmin &&
          !readOnly && (
            <>
              <Link
                to="/shop/orders/new"
                state={{
                  customer: { id: data.id, name: data.name, phone: data.phone, balance: data.balance },
                }}
              >
                <Button>+ {t('orders.new')}</Button>
              </Link>
              <Button variant="secondary" onClick={() => setEditing(true)}>
                {t('products.edit')}
              </Button>
              <Button variant="secondary" onClick={() => setEntry({ target, type: 'debt' })}>
                + {t('customers.type_debt')}
              </Button>
              {hasAdvance && (
                <Button variant="secondary" onClick={() => setEntry({ target, type: 'refund' })}>
                  {t('customers.type_refund')}
                </Button>
              )}
              <Button onClick={() => setEntry({ target, type: 'payment' })}>
                {t('customers.take_payment')}
              </Button>
            </>
          )
        }
      />

      {!data.is_active && <Alert tone="warning">{t('customers.inactive_notice')}</Alert>}

      {isAdmin && (
        <section className="grid grid-cols-2 gap-3 sm:gap-4 xl:grid-cols-4">
          <div className="card col-span-2 flex flex-col gap-3 p-4 xl:col-span-1">
            <div className="flex items-center justify-between gap-4">
              <BalanceBadge balance={balance} size="lg" />
              <IconWallet className="text-faint" size={28} />
            </div>
            {(data.credit_limit || (compareMoney(balance, '0') > 0 && data.debt_due_date)) && (
              <dl className="flex flex-wrap gap-x-6 gap-y-2 border-t border-line pt-3 text-sm">
                {compareMoney(balance, '0') > 0 && (
                  <div>
                    <dt className="text-xs text-muted">{t('debts.due_date')}</dt>
                    <dd>
                      <DueDateBadge date={data.debt_due_date} />
                    </dd>
                  </div>
                )}
                {data.credit_limit && (
                  <div>
                    <dt className="text-xs text-muted">{t('customers.credit_limit')}</dt>
                    <dd
                      className={cn(
                        'font-medium tabular-nums',
                        compareMoney(balance, data.credit_limit) > 0 && 'text-red-600 dark:text-red-400',
                      )}
                    >
                      {formatMoney(data.credit_limit)}
                    </dd>
                  </div>
                )}
              </dl>
            )}
          </div>
          <StatCard
            label={t('customers.total_paid')}
            value={summary.data ? formatMoney(summary.data.total_paid) : '—'}
            hint={
              summary.data?.last_payment_at
                ? t('customers.last_payment', { date: formatDate(summary.data.last_payment_at) })
                : undefined
            }
            loading={summary.isPending}
          />
          <StatCard
            label={t('customers.orders_count')}
            value={summary.data?.orders_count ?? '—'}
            loading={summary.isPending}
          />
          <StatCard
            label={t('customers.revenue')}
            value={summary.data ? formatMoney(summary.data.revenue) : '—'}
            loading={summary.isPending}
          />
        </section>
      )}

      <div className="grid gap-4 xl:grid-cols-3">
        <Panel title={t('customers.info')} className="xl:order-2">
          <dl className="flex flex-col gap-3 px-5 pb-5 text-sm">
            <div>
              <dt className="text-xs text-muted">{t('customers.address')}</dt>
              <dd>{data.address || '—'}</dd>
            </div>
            <div>
              <dt className="text-xs text-muted">{t('customers.telegram')}</dt>
              <dd>
                {isAdmin ? (
                  <CustomerTelegramCard customer={data} />
                ) : data.telegram_username ? (
                  `@${data.telegram_username}`
                ) : (
                  '—'
                )}
              </dd>
            </div>
            <div>
              <dt className="text-xs text-muted">{t('customers.location')}</dt>
              <dd>
                {mapLink ? (
                  <a
                    href={mapLink}
                    target="_blank"
                    rel="noreferrer"
                    className="inline-flex items-center gap-1 text-brand-600 hover:underline dark:text-brand-300"
                  >
                    {data.latitude}, {data.longitude} <IconArrowRight size={12} />
                  </a>
                ) : (
                  <Badge tone="warning" dot>
                    {t('customers.no_location')}
                  </Badge>
                )}
              </dd>
            </div>
            {isAdmin && data.note && (
              <div>
                <dt className="text-xs text-muted">{t('customers.note')}</dt>
                <dd className="whitespace-pre-wrap">{data.note}</dd>
              </div>
            )}
            <div>
              <dt className="text-xs text-muted">{t('customers.created')}</dt>
              <dd>{formatDate(data.created_at)}</dd>
            </div>
          </dl>
        </Panel>

        {isAdmin ? (
          <section className="card overflow-hidden xl:order-1 xl:col-span-2">
            <div className="flex items-center justify-between gap-3 border-b border-line px-5 py-3">
              <Segmented
                label={t('customers.info')}
                value={tab}
                onChange={setTab}
                options={[
                  { value: 'ledger', label: t('customers.tab_ledger') },
                  { value: 'orders', label: t('customers.tab_orders') },
                ]}
              />
            </div>
            {tab === 'ledger' ? <Ledger customer={data} /> : <CustomerOrders customerId={data.id} />}
          </section>
        ) : (
          <div className="xl:order-1 xl:col-span-2">
            <Alert tone="info">{t('customers.agent_notice')}</Alert>
          </div>
        )}
      </div>

      <CustomerFormModal
        open={editing}
        customer={data}
        canEditPrivate={isAdmin}
        onClose={() => setEditing(false)}
      />
      <DebtEntryModal
        target={entry?.target ?? null}
        initialType={entry?.type}
        onClose={() => setEntry(null)}
      />
    </div>
  )
}

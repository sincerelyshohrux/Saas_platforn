import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Link } from 'react-router'

import { useAuthStore } from '@/features/auth/store'
import { useDebounce } from '@/shared/hooks/useDebounce'
import { Alert } from '@/shared/ui/Alert'
import { Button } from '@/shared/ui/Button'
import { EmptyState } from '@/shared/ui/EmptyState'
import { IconWallet } from '@/shared/ui/icons'
import { Input } from '@/shared/ui/Input'
import { PageHeader } from '@/shared/ui/PageHeader'
import { Pagination } from '@/shared/ui/Pagination'
import { Segmented } from '@/shared/ui/Segmented'
import { Skeleton } from '@/shared/ui/Skeleton'
import { StatCard } from '@/shared/ui/StatCard'
import { formatDate } from '@/shared/utils/date'
import { cn } from '@/shared/ui/cn'
import { compareMoney, formatMoney } from '@/shared/utils/money'
import { formatPhone } from '@/shared/utils/phone'

import { BalanceBadge } from '../components/BalanceBadge'
import { DebtEntryModal, type DebtTarget } from '../components/DebtEntryModal'
import { DueDateBadge } from '../components/DueDateBadge'
import { useDebtors, useDebtStats } from '../hooks'

const PAGE_SIZE = 25

export default function DebtsPage() {
  const { t } = useTranslation()
  const readOnly = useAuthStore((state) => Boolean(state.user?.subscription_read_only))
  const [tab, setTab] = useState<'debt' | 'overdue' | 'advance'>('debt')
  const kind = tab === 'advance' ? 'advance' : 'debt'
  const [page, setPage] = useState(1)
  const [searchText, setSearchText] = useState('')
  const search = useDebounce(searchText.trim(), 300)
  const stats = useDebtStats()
  const debtors = useDebtors(kind, {
    page,
    page_size: PAGE_SIZE,
    search: search || undefined,
    overdue: tab === 'overdue' ? 'true' : undefined,
  })
  const [target, setTarget] = useState<{ target: DebtTarget; type: 'payment' | 'refund' } | null>(null)
  const rows = debtors.data?.results ?? []

  return (
    <div className="flex flex-col gap-6">
      <PageHeader title={t('debts.title')} subtitle={t('debts.subtitle')} />

      <section className="grid grid-cols-2 gap-3 sm:grid-cols-3 sm:gap-4">
        <StatCard
          label={t('customers.kpi_debt')}
          value={stats.data ? formatMoney(stats.data.total_debt) : '—'}
          hint={stats.data ? t('debts.customers_count', { count: stats.data.debtors_count }) : undefined}
          tone={stats.data && stats.data.debtors_count > 0 ? 'danger' : 'default'}
          loading={stats.isPending}
          icon={<IconWallet size={16} />}
        />
        <StatCard
          label={t('debts.kpi_overdue')}
          value={stats.data ? formatMoney(stats.data.overdue_debt) : '—'}
          hint={stats.data ? t('debts.customers_count', { count: stats.data.overdue_count }) : undefined}
          tone={stats.data && stats.data.overdue_count > 0 ? 'warning' : 'default'}
          loading={stats.isPending}
          icon={<IconWallet size={16} />}
        />
        <StatCard
          label={t('customers.kpi_advance')}
          value={stats.data ? formatMoney(stats.data.total_advance) : '—'}
          hint={stats.data ? t('debts.customers_count', { count: stats.data.advances_count }) : undefined}
          loading={stats.isPending}
          icon={<IconWallet size={16} />}
        />
      </section>

      <section className="card overflow-hidden">
        <div className="flex flex-wrap items-end justify-between gap-3 border-b border-line px-4 py-3">
          <Segmented
            label={t('debts.title')}
            value={tab}
            onChange={(value) => {
              setTab(value)
              setPage(1)
            }}
            options={[
              { value: 'debt', label: t('debts.tab_debtors') },
              { value: 'overdue', label: t('debts.tab_overdue') },
              { value: 'advance', label: t('debts.tab_advances') },
            ]}
          />
          <div className="w-full sm:w-72">
            <Input
              type="search"
              aria-label={t('common.search')}
              placeholder={t('customers.search_placeholder')}
              value={searchText}
              onChange={(event) => {
                setSearchText(event.target.value)
                setPage(1)
              }}
            />
          </div>
        </div>

        {debtors.isError ? (
          <div className="p-4">
            <Alert tone="error">{t('common.load_error')}</Alert>
          </div>
        ) : !debtors.isPending && rows.length === 0 ? (
          <EmptyState
            title={
              tab === 'overdue'
                ? t('debts.empty_overdue')
                : kind === 'debt'
                  ? t('debts.empty_debtors')
                  : t('debts.empty_advances')
            }
            icon={<IconWallet />}
          />
        ) : (
          <>
            <div className="overflow-x-auto">
              <table className="w-full min-w-[640px] text-left text-sm">
                <thead className="table-head">
                  <tr>
                    <th scope="col" className="px-4 py-3">
                      {t('customers.col_customer')}
                    </th>
                    <th scope="col" className="px-4 py-3">
                      {t('customers.balance')}
                    </th>
                    {kind === 'debt' && (
                      <th scope="col" className="px-4 py-3">
                        {t('debts.due_date')}
                      </th>
                    )}
                    <th scope="col" className="px-4 py-3">
                      {t('debts.last_payment')}
                    </th>
                    <th scope="col" className="px-4 py-3 text-right">
                      {t('common.actions')}
                    </th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-line">
                  {debtors.isPending
                    ? Array.from({ length: 6 }, (_, row) => (
                        <tr key={row}>
                          {Array.from({ length: kind === 'debt' ? 5 : 4 }, (__, cell) => (
                            <td key={cell} className="px-4 py-3">
                              <Skeleton className="h-6" />
                            </td>
                          ))}
                        </tr>
                      ))
                    : rows.map((row) => (
                        <tr key={row.customer_id} className="table-row">
                          <td className="px-4 py-3">
                            <Link
                              to={`/shop/customers/${row.customer_id}`}
                              className="font-medium hover:underline"
                            >
                              {row.customer_name}
                            </Link>
                            <p className="text-xs text-faint">{formatPhone(row.phone || null)}</p>
                          </td>
                          <td className="px-4 py-3">
                            <BalanceBadge balance={row.balance} />
                            {row.credit_limit !== null && kind === 'debt' && (
                              <p
                                className={cn(
                                  'mt-1 text-xs',
                                  compareMoney(row.balance, row.credit_limit) > 0
                                    ? 'font-medium text-red-600 dark:text-red-400'
                                    : 'text-faint',
                                )}
                              >
                                {t('customers.limit_short', { amount: formatMoney(row.credit_limit) })}
                              </p>
                            )}
                          </td>
                          {kind === 'debt' && (
                            <td className="px-4 py-3">
                              <DueDateBadge date={row.debt_due_date} />
                            </td>
                          )}
                          <td className="px-4 py-3 whitespace-nowrap text-muted">
                            {row.last_payment_at ? formatDate(row.last_payment_at) : t('debts.never_paid')}
                          </td>
                          <td className="px-4 py-3 text-right">
                            {!readOnly && (
                              <Button
                                size="sm"
                                variant={kind === 'debt' ? 'primary' : 'secondary'}
                                onClick={() =>
                                  setTarget({
                                    target: {
                                      id: row.customer_id,
                                      name: row.customer_name,
                                      balance: row.balance,
                                    },
                                    type: kind === 'debt' ? 'payment' : 'refund',
                                  })
                                }
                              >
                                {kind === 'debt' ? t('customers.take_payment') : t('customers.type_refund')}
                              </Button>
                            )}
                          </td>
                        </tr>
                      ))}
                </tbody>
              </table>
            </div>
            {debtors.data && (
              <div className="border-t border-line px-3">
                <Pagination
                  page={page}
                  pageSize={PAGE_SIZE}
                  count={debtors.data.count}
                  onPageChange={setPage}
                />
              </div>
            )}
          </>
        )}
      </section>

      <DebtEntryModal
        target={target?.target ?? null}
        initialType={target?.type}
        onClose={() => setTarget(null)}
      />
    </div>
  )
}

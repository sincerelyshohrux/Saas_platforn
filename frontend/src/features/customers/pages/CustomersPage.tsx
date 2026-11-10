import { useEffect, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Link, useNavigate, useSearchParams } from 'react-router'

import { REGIONS, type Region } from '@/features/admin/types'
import { useAuthStore } from '@/features/auth/store'
import { useDebounce } from '@/shared/hooks/useDebounce'
import { Alert } from '@/shared/ui/Alert'
import { Badge } from '@/shared/ui/Badge'
import { Button } from '@/shared/ui/Button'
import { cn } from '@/shared/ui/cn'
import { EmptyState } from '@/shared/ui/EmptyState'
import { IconAlert, IconGrid, IconList, IconStore, IconWallet } from '@/shared/ui/icons'
import { Input } from '@/shared/ui/Input'
import { PageHeader } from '@/shared/ui/PageHeader'
import { Pagination } from '@/shared/ui/Pagination'
import { Segmented } from '@/shared/ui/Segmented'
import { Select } from '@/shared/ui/Select'
import { Skeleton } from '@/shared/ui/Skeleton'
import { StatCard } from '@/shared/ui/StatCard'
import { formatDate } from '@/shared/utils/date'
import { formatMoney } from '@/shared/utils/money'
import { formatPhone } from '@/shared/utils/phone'

import { BalanceBadge } from '../components/BalanceBadge'
import { CustomerFormModal } from '../components/CustomerFormModal'
import { CustomersMap } from '../components/CustomersMap'
import { useCustomerPins, useCustomers, useDebtStats } from '../hooks'
import type { CustomerListParams, CustomerOrdering, CustomerTab } from '../types'

const PAGE_SIZE = 25
const TABS: readonly CustomerTab[] = ['all', 'debt', 'advance']
const ORDERINGS: readonly CustomerOrdering[] = [
  'name',
  '-name',
  'balance',
  '-balance',
  'last_order_at',
  '-last_order_at',
]

function pick<T extends string>(value: string | null, allowed: readonly T[]): T | undefined {
  return allowed.find((item) => item === value)
}

function Kpis() {
  const { t } = useTranslation()
  const stats = useDebtStats()
  const data = stats.data
  return (
    <section className="grid grid-cols-2 gap-3 sm:gap-4 xl:grid-cols-4">
      <StatCard
        label={t('customers.kpi_debt')}
        value={data ? formatMoney(data.total_debt) : '—'}
        tone={data && data.debtors_count > 0 ? 'danger' : 'default'}
        loading={stats.isPending}
        icon={<IconWallet size={16} />}
      />
      <StatCard
        label={t('customers.kpi_debtors')}
        value={data?.debtors_count ?? '—'}
        loading={stats.isPending}
        icon={<IconAlert size={16} />}
      />
      <StatCard
        label={t('customers.kpi_advance')}
        value={data ? formatMoney(data.total_advance) : '—'}
        loading={stats.isPending}
        icon={<IconWallet size={16} />}
      />
      <StatCard
        label={t('customers.kpi_advances')}
        value={data?.advances_count ?? '—'}
        loading={stats.isPending}
        icon={<IconStore size={16} />}
      />
    </section>
  )
}

export default function CustomersPage() {
  const { t } = useTranslation()
  const navigate = useNavigate()
  const isAdmin = useAuthStore((state) => state.user?.role === 'SHOP_ADMIN')
  const readOnly = useAuthStore((state) => Boolean(state.user?.subscription_read_only))
  const [searchParams, setSearchParams] = useSearchParams()
  const [searchText, setSearchText] = useState(searchParams.get('search') ?? '')
  const search = useDebounce(searchText.trim(), 300)

  const page = Math.max(1, Number(searchParams.get('page')) || 1)
  const tab = (isAdmin && pick(searchParams.get('tab'), TABS)) || 'all'
  const view = (isAdmin && pick(searchParams.get('view'), ['table', 'map'] as const)) || 'table'
  const region = pick(searchParams.get('region'), REGIONS)
  const status = isAdmin ? pick(searchParams.get('is_active'), ['true', 'false'] as const) : undefined
  const ordering = pick(searchParams.get('ordering'), ORDERINGS) ?? (tab === 'debt' ? '-balance' : 'name')

  const params: CustomerListParams = {
    page,
    page_size: PAGE_SIZE,
    search: search || undefined,
    region,
    is_active: status,
    ordering,
    ...(tab === 'debt' ? { has_debt: 'true' as const } : {}),
    ...(tab === 'advance' ? { has_advance: 'true' as const } : {}),
  }
  const customers = useCustomers(params)
  const pins = useCustomerPins(isAdmin && view === 'map')

  function updateParams(patch: Record<string, string | undefined>, resetPage = true) {
    setSearchParams(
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
    setSearchParams(
      (prev) => {
        if ((prev.get('search') ?? '') === search) return prev
        const next = new URLSearchParams(prev)
        if (search) next.set('search', search)
        else next.delete('search')
        next.delete('page')
        return next
      },
      { replace: true },
    )
  }, [search, setSearchParams])

  const [formOpen, setFormOpen] = useState(false)
  const rows = customers.data?.results ?? []

  return (
    <div className="flex flex-col gap-6">
      <PageHeader
        title={t('customers.title')}
        subtitle={isAdmin ? t('customers.subtitle') : t('customers.subtitle_agent')}
        actions={!readOnly && <Button onClick={() => setFormOpen(true)}>+ {t('customers.create')}</Button>}
      />

      {isAdmin && <Kpis />}

      <section className="grid gap-3 sm:grid-cols-3">
        <Input
          label={t('common.search')}
          type="search"
          placeholder={t('customers.search_placeholder')}
          value={searchText}
          onChange={(event) => setSearchText(event.target.value)}
        />
        <Select
          label={t('shops.filter_region')}
          placeholder={t('common.all')}
          options={REGIONS.map((code) => ({ value: code, label: t(`regions.${code}`) }))}
          value={region ?? ''}
          onChange={(event) => updateParams({ region: (event.target.value as Region) || undefined })}
        />
        {isAdmin && (
          <Select
            label={t('products.filter_status')}
            placeholder={t('common.all')}
            options={[
              { value: 'true', label: t('products.active') },
              { value: 'false', label: t('products.inactive') },
            ]}
            value={status ?? ''}
            onChange={(event) => updateParams({ is_active: event.target.value || undefined })}
          />
        )}
      </section>

      <section className="card overflow-hidden">
        <div className="flex flex-wrap items-center justify-between gap-3 border-b border-line px-4 py-3">
          {isAdmin ? (
            <Segmented
              label={t('customers.title')}
              value={tab}
              onChange={(value) =>
                updateParams({ tab: value === 'all' ? undefined : value, ordering: undefined })
              }
              options={TABS.map((value) => ({ value, label: t(`customers.tab_${value}`) }))}
            />
          ) : (
            <p className="text-xs text-muted">
              {customers.data ? t('customers.count', { count: customers.data.count }) : ' '}
            </p>
          )}
          {isAdmin && (
            <Segmented
              label={t('products.view')}
              value={view}
              onChange={(value) => updateParams({ view: value === 'table' ? undefined : value }, false)}
              options={[
                { value: 'table', label: <IconList size={14} />, title: t('products.view_table') },
                { value: 'map', label: <IconGrid size={14} />, title: t('customers.view_map') },
              ]}
            />
          )}
        </div>

        {view === 'map' ? (
          pins.isPending ? (
            <Skeleton className="m-4 h-80" />
          ) : pins.data?.length ? (
            <CustomersMap pins={pins.data} />
          ) : (
            <EmptyState title={t('customers.map_empty')} text={t('customers.map_empty_text')} />
          )
        ) : customers.isError ? (
          <div className="p-4">
            <Alert tone="error">{t('common.load_error')}</Alert>
          </div>
        ) : !customers.isPending && rows.length === 0 ? (
          <EmptyState
            title={
              search || region || tab !== 'all' ? t('customers.empty_filtered') : t('customers.empty_title')
            }
            text={search || region || tab !== 'all' ? undefined : t('customers.empty_text')}
            icon={<IconStore />}
          />
        ) : (
          <>
            <div className="overflow-x-auto">
              <table className="w-full min-w-[720px] text-left text-sm">
                <thead className="table-head">
                  <tr>
                    <th scope="col" className="px-4 py-3">
                      {t('customers.col_customer')}
                    </th>
                    <th scope="col" className="px-4 py-3">
                      {t('customers.address')}
                    </th>
                    {isAdmin && (
                      <th scope="col" className="px-4 py-3">
                        <button
                          type="button"
                          className="inline-flex items-center gap-1 uppercase hover:text-fg"
                          onClick={() =>
                            updateParams({ ordering: ordering === '-balance' ? 'balance' : '-balance' })
                          }
                        >
                          {t('customers.balance')}
                          <span aria-hidden="true">
                            {ordering === '-balance' ? '▼' : ordering === 'balance' ? '▲' : '↕'}
                          </span>
                        </button>
                      </th>
                    )}
                    <th scope="col" className="px-4 py-3">
                      {t('customers.last_order')}
                    </th>
                    <th scope="col" className="px-4 py-3">
                      {t('customers.location')}
                    </th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-line">
                  {customers.isPending
                    ? Array.from({ length: 8 }, (_, row) => (
                        <tr key={row}>
                          {Array.from({ length: isAdmin ? 5 : 4 }, (__, cell) => (
                            <td key={cell} className="px-4 py-3">
                              <Skeleton className="h-6" />
                            </td>
                          ))}
                        </tr>
                      ))
                    : rows.map((customer) => (
                        <tr
                          key={customer.id}
                          className={cn('table-row cursor-pointer', !customer.is_active && 'opacity-60')}
                          onClick={() => void navigate(`/shop/customers/${customer.id}`)}
                        >
                          <td className="px-4 py-3">
                            <Link
                              to={`/shop/customers/${customer.id}`}
                              className="font-medium hover:underline"
                              onClick={(event) => event.stopPropagation()}
                            >
                              {customer.name}
                            </Link>
                            <p className="text-xs text-faint">{formatPhone(customer.phone || null)}</p>
                          </td>
                          <td className="max-w-64 px-4 py-3">
                            <p className="truncate">{customer.address || '—'}</p>
                            <p className="text-xs text-faint">
                              {customer.region ? t(`regions.${customer.region}`) : ''}
                            </p>
                          </td>
                          {isAdmin && (
                            <td className="px-4 py-3">
                              <BalanceBadge balance={customer.balance ?? '0.00'} />
                            </td>
                          )}
                          <td className="px-4 py-3 whitespace-nowrap text-muted">
                            {customer.last_order_at ? formatDate(customer.last_order_at) : '—'}
                          </td>
                          <td className="px-4 py-3">
                            {customer.has_location ? (
                              <Badge tone="success" dot>
                                {t('customers.on_map')}
                              </Badge>
                            ) : (
                              <Badge tone="warning" dot>
                                {t('customers.no_location')}
                              </Badge>
                            )}
                          </td>
                        </tr>
                      ))}
                </tbody>
              </table>
            </div>
            {customers.data && (
              <div className="border-t border-line px-3">
                <Pagination
                  page={page}
                  pageSize={PAGE_SIZE}
                  count={customers.data.count}
                  onPageChange={(next) => updateParams({ page: String(next) }, false)}
                />
              </div>
            )}
          </>
        )}
      </section>

      <CustomerFormModal
        open={formOpen}
        customer={null}
        canEditPrivate={isAdmin}
        onClose={() => setFormOpen(false)}
        onSaved={(customer) => isAdmin && void navigate(`/shop/customers/${customer.id}`)}
      />
    </div>
  )
}

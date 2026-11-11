import { useTranslation } from 'react-i18next'
import { Link } from 'react-router'

import { Alert } from '@/shared/ui/Alert'
import { BarChart } from '@/shared/ui/charts/BarChart'
import { EmptyState } from '@/shared/ui/EmptyState'
import { Panel } from '@/shared/ui/PageHeader'
import { Skeleton } from '@/shared/ui/Skeleton'
import { formatCompact, formatMoney } from '@/shared/utils/money'
import { formatPhone } from '@/shared/utils/phone'
import { formatQuantity } from '@/shared/utils/quantity'

import { dailyPoints, monthlyPoints } from '../chartData'
import { useDaily, useMonthly, useSources, useTopCustomers, useTopProducts } from '../hooks'

const REVENUE = 'var(--chart-1)'
const PROFIT = 'var(--chart-2)'

export function DailyChartPanel({
  from,
  to,
  title,
  subtitle,
  action,
}: {
  from: string
  to: string
  title: string
  subtitle?: string
  action?: React.ReactNode
}) {
  const { t } = useTranslation()
  const query = useDaily(from, to)
  return (
    <Panel title={title} subtitle={subtitle} action={action}>
      <div className="px-5 pb-4" data-testid="daily-chart">
        {query.isError ? (
          <Alert tone="error">{t('common.load_error')}</Alert>
        ) : !query.data ? (
          <Skeleton className="h-[220px]" />
        ) : (
          <BarChart
            caption={title}
            data={dailyPoints(query.data)}
            series={[{ key: 'revenue', label: t('analytics.revenue'), color: REVENUE }]}
            formatAxis={formatCompact}
            empty={t('analytics.no_sales')}
          />
        )}
      </div>
    </Panel>
  )
}

export function MonthlyChartPanel() {
  const { t } = useTranslation()
  const query = useMonthly(12)
  return (
    <Panel title={t('analytics.monthly_title')} subtitle={t('analytics.monthly_subtitle')}>
      <div className="px-5 pb-4">
        {query.isError ? (
          <Alert tone="error">{t('common.load_error')}</Alert>
        ) : !query.data ? (
          <Skeleton className="h-[240px]" />
        ) : (
          <BarChart
            height={240}
            caption={t('analytics.monthly_title')}
            data={monthlyPoints(query.data)}
            series={[
              { key: 'revenue', label: t('analytics.revenue'), color: REVENUE },
              { key: 'profit', label: t('analytics.profit'), color: PROFIT },
            ]}
            formatAxis={formatCompact}
            empty={t('analytics.no_sales')}
          />
        )}
      </div>
    </Panel>
  )
}

export function SourcesPanel({ month }: { month?: string }) {
  const { t } = useTranslation()
  const query = useSources(month)
  const rows = query.data ?? []
  const total = rows.reduce((sum, row) => sum + row.orders_count, 0)
  return (
    <Panel title={t('analytics.sources_title')} subtitle={t('analytics.sources_subtitle')}>
      <div className="flex flex-col gap-3 px-5 pb-5">
        {!query.data ? (
          <Skeleton className="h-24" />
        ) : total === 0 ? (
          <p className="py-4 text-center text-sm text-muted">{t('analytics.no_sales')}</p>
        ) : (
          rows.map((row) => {
            const share = Math.round((row.orders_count * 100) / total)
            return (
              <div key={row.source} className="flex flex-col gap-1">
                <div className="flex items-baseline justify-between gap-3 text-sm">
                  <span className="font-medium">{t(`orders.source_${row.source}`)}</span>
                  <span className="text-xs text-muted tabular-nums">
                    {t('analytics.orders_n', { count: row.orders_count })} · {formatMoney(row.total)} ·{' '}
                    {share}%
                  </span>
                </div>
                <div className="h-2 overflow-hidden rounded-full bg-subtle" aria-hidden="true">
                  <div className="h-full rounded-full" style={{ width: `${share}%`, background: REVENUE }} />
                </div>
              </div>
            )
          })
        )}
      </div>
    </Panel>
  )
}

export function TopProductsPanel({ month }: { month?: string }) {
  const { t } = useTranslation()
  const query = useTopProducts(month, 10)
  return (
    <Panel title={t('analytics.top_products')}>
      {!query.data ? (
        <Skeleton className="mx-5 mb-5 h-40" />
      ) : query.data.length === 0 ? (
        <EmptyState title={t('analytics.no_sales')} />
      ) : (
        <div className="overflow-x-auto">
          <table className="w-full min-w-[520px] text-left text-sm">
            <thead className="table-head">
              <tr>
                <th className="px-5 py-2">{t('products.col_product')}</th>
                <th className="px-5 py-2 text-right">{t('analytics.sold')}</th>
                <th className="px-5 py-2 text-right">{t('analytics.revenue')}</th>
                <th className="px-5 py-2 text-right">{t('analytics.profit')}</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-line">
              {query.data.map((row, index) => (
                <tr key={row.product_id}>
                  <td className="px-5 py-2">
                    <span className="mr-2 text-xs text-faint tabular-nums">{index + 1}</span>
                    <span className="font-medium">{row.name}</span>
                    <span className="ml-1 font-mono text-xs text-faint">{row.code}</span>
                  </td>
                  <td className="px-5 py-2 text-right whitespace-nowrap tabular-nums">
                    {formatQuantity(row.quantity, row.unit)}
                    {Number(row.bonus_quantity) > 0 && (
                      <span className="block text-xs text-faint">
                        +{formatQuantity(row.bonus_quantity)} {t('orders.bonus')}
                      </span>
                    )}
                  </td>
                  <td className="px-5 py-2 text-right font-medium whitespace-nowrap tabular-nums">
                    {formatMoney(row.revenue)}
                  </td>
                  <td className="px-5 py-2 text-right whitespace-nowrap text-muted tabular-nums">
                    {formatMoney(row.profit)}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </Panel>
  )
}

export function TopCustomersPanel({ month }: { month?: string }) {
  const { t } = useTranslation()
  const query = useTopCustomers(month, 10)
  return (
    <Panel title={t('analytics.top_customers')}>
      {!query.data ? (
        <Skeleton className="mx-5 mb-5 h-40" />
      ) : query.data.length === 0 ? (
        <EmptyState title={t('analytics.no_sales')} />
      ) : (
        <div className="overflow-x-auto">
          <table className="w-full min-w-[520px] text-left text-sm">
            <thead className="table-head">
              <tr>
                <th className="px-5 py-2">{t('orders.customer')}</th>
                <th className="px-5 py-2 text-right">{t('analytics.orders')}</th>
                <th className="px-5 py-2 text-right">{t('analytics.revenue')}</th>
                <th className="px-5 py-2 text-right">{t('customers.balance')}</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-line">
              {query.data.map((row, index) => (
                <tr key={row.customer_id}>
                  <td className="px-5 py-2">
                    <span className="mr-2 text-xs text-faint tabular-nums">{index + 1}</span>
                    <Link to={`/shop/customers/${row.customer_id}`} className="font-medium hover:underline">
                      {row.name}
                    </Link>
                    <span className="block text-xs text-faint">{formatPhone(row.phone || null)}</span>
                  </td>
                  <td className="px-5 py-2 text-right tabular-nums">{row.orders_count}</td>
                  <td className="px-5 py-2 text-right font-medium whitespace-nowrap tabular-nums">
                    {formatMoney(row.revenue)}
                  </td>
                  <td className="px-5 py-2 text-right whitespace-nowrap text-muted tabular-nums">
                    {formatMoney(row.balance)}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </Panel>
  )
}

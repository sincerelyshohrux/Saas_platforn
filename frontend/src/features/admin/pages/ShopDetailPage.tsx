import { useState, type ReactNode } from 'react'
import { useTranslation } from 'react-i18next'
import { Link, useParams } from 'react-router'

import { monthlyPoints } from '@/features/analytics/chartData'
import { Alert } from '@/shared/ui/Alert'
import { Badge } from '@/shared/ui/Badge'
import { BarChart } from '@/shared/ui/charts/BarChart'
import { Input } from '@/shared/ui/Input'
import { PageHeader, Panel } from '@/shared/ui/PageHeader'
import { Skeleton } from '@/shared/ui/Skeleton'
import { StatCard } from '@/shared/ui/StatCard'
import { currentMonth, formatDate, formatDateTime } from '@/shared/utils/date'
import { formatCompact, formatMoney } from '@/shared/utils/money'
import { formatPhone } from '@/shared/utils/phone'
import { formatQuantity } from '@/shared/utils/quantity'

import { AuditFeed } from '../components/AuditFeed'
import { useShopOverview } from '../shopOverview'

const money = (value: string) => formatMoney(value, { currency: true })

function Ranked({
  empty,
  rows,
}: {
  empty: string
  rows: { key: string; title: ReactNode; sub: string; value: string }[]
}) {
  if (rows.length === 0) return <p className="px-5 pb-5 text-sm text-muted">{empty}</p>
  return (
    <ol className="divide-y divide-line px-5 pb-3">
      {rows.map((row, index) => (
        <li key={row.key} className="flex items-center gap-3 py-2 text-sm">
          <span className="w-5 shrink-0 text-right text-xs text-faint tabular-nums">{index + 1}</span>
          <span className="min-w-0 flex-1">
            <span className="block truncate font-medium">{row.title}</span>
            <span className="block truncate text-xs text-muted">{row.sub}</span>
          </span>
          <span className="shrink-0 font-semibold tabular-nums">{row.value}</span>
        </li>
      ))}
    </ol>
  )
}

/** Super admin: one shop at a glance — figures, people, latest orders and everything they did. Read-only. */
export default function ShopDetailPage() {
  const { t } = useTranslation()
  const { shopId = '' } = useParams()
  const [month, setMonth] = useState(currentMonth())
  const query = useShopOverview(shopId, month)
  const data = query.data

  if (query.isError) {
    return (
      <div className="flex flex-col gap-4">
        <Link to="/admin/shops" className="text-sm text-brand-600 hover:underline">
          ← {t('shop_profile.back')}
        </Link>
        <Alert tone="error">{t('common.load_error')}</Alert>
      </div>
    )
  }

  const shop = data?.shop
  const summary = data?.summary
  const loading = !data

  return (
    <div className="flex flex-col gap-6">
      <Link to="/admin/shops" className="text-sm text-brand-600 hover:underline">
        ← {t('shop_profile.back')}
      </Link>
      <PageHeader
        title={shop?.name ?? '…'}
        subtitle={
          shop
            ? [shop.slug, shop.admin?.username, formatPhone(shop.phone || null), shop.region_display]
                .filter((part) => part && part !== '—')
                .join(' · ')
            : undefined
        }
        actions={
          <div className="w-40">
            <Input
              type="month"
              aria-label={t('shop_profile.month')}
              value={month}
              max={currentMonth()}
              onChange={(event) => setMonth(event.target.value || currentMonth())}
            />
          </div>
        }
      />

      {shop && data && (
        <div className="flex flex-wrap gap-2" data-testid="shop-badges">
          <Badge tone={shop.is_active ? 'success' : 'danger'} dot>
            {shop.is_active ? t('shops.status_active') : t('shops.status_blocked')}
          </Badge>
          <Badge tone="info">
            {shop.plan_expires_at
              ? t('shop_profile.plan_until', { date: formatDate(shop.plan_expires_at) })
              : t('shop_profile.unlimited')}
          </Badge>
          {!data.telegram_enabled && <Badge tone="warning">{t('shop_profile.bot_paused')}</Badge>}
          <Badge>{t('shop_profile.last_activity', { time: formatDateTime(data.last_activity_at) })}</Badge>
        </div>
      )}

      <section className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <StatCard
          label={t('analytics.revenue')}
          loading={loading}
          value={summary ? money(summary.revenue) : ''}
          deltaPct={summary?.revenue_change_pct}
        />
        <StatCard
          label={t('analytics.profit')}
          loading={loading}
          value={summary ? money(summary.profit) : ''}
          deltaPct={summary?.profit_change_pct}
        />
        <StatCard
          label={t('shop_profile.orders')}
          loading={loading}
          value={summary?.orders_count ?? ''}
          deltaPct={summary?.orders_change_pct}
          hint={data ? t('shop_profile.orders_all_time', { count: data.orders_total }) : undefined}
        />
        <StatCard
          label={t('shop_profile.average_order')}
          loading={loading}
          value={summary ? money(summary.average_order) : ''}
        />
        <StatCard
          label={t('shop_profile.customers')}
          loading={loading}
          value={data?.receivables.active_customers ?? ''}
          hint={data ? t('shop_profile.customers_total', { count: data.receivables.customers }) : undefined}
        />
        <StatCard
          label={t('shop_profile.debt')}
          loading={loading}
          tone={data && Number(data.receivables.debt_total) > 0 ? 'warning' : 'default'}
          value={data ? money(data.receivables.debt_total) : ''}
          hint={data ? t('shop_profile.debtors', { count: data.receivables.debtors }) : undefined}
        />
        <StatCard
          label={t('shop_profile.advance')}
          loading={loading}
          value={data ? money(data.receivables.advance_total) : ''}
        />
        <StatCard
          label={t('shop_profile.stock_value')}
          loading={loading}
          value={data ? money(data.catalog.stock_value_at_cost) : ''}
          hint={
            data
              ? t('shop_profile.products', {
                  count: data.catalog.active_count,
                  out: data.catalog.out_of_stock_count,
                })
              : undefined
          }
        />
      </section>

      <Panel title={t('analytics.monthly_title')}>
        <div className="px-5 pb-4">
          {!data ? (
            <Skeleton className="h-[220px]" />
          ) : (
            <BarChart
              height={220}
              caption={t('analytics.monthly_title')}
              data={monthlyPoints(data.monthly)}
              series={[
                { key: 'revenue', label: t('analytics.revenue'), color: 'var(--chart-1)' },
                { key: 'profit', label: t('analytics.profit'), color: 'var(--chart-2)' },
              ]}
              formatAxis={formatCompact}
              empty={t('analytics.no_sales')}
            />
          )}
        </div>
      </Panel>

      <div className="grid gap-6 lg:grid-cols-2">
        <Panel title={t('shop_profile.top_products')}>
          {data ? (
            <Ranked
              empty={t('analytics.no_sales')}
              rows={data.top_products.map((row) => ({
                key: row.product_id,
                title: row.name,
                sub: `${row.code} · ${formatQuantity(row.quantity, row.unit)}`,
                value: money(row.revenue),
              }))}
            />
          ) : (
            <Skeleton className="mx-5 mb-5 h-32" />
          )}
        </Panel>
        <Panel title={t('shop_profile.top_customers')}>
          {data ? (
            <Ranked
              empty={t('analytics.no_sales')}
              rows={data.top_customers.map((row) => ({
                key: row.customer_id,
                title: row.name,
                sub: t('shop_profile.customer_line', {
                  count: row.orders_count,
                  balance: money(row.balance),
                }),
                value: money(row.revenue),
              }))}
            />
          ) : (
            <Skeleton className="mx-5 mb-5 h-32" />
          )}
        </Panel>
      </div>

      <Panel title={t('shop_profile.recent_orders')}>
        {!data ? (
          <Skeleton className="mx-5 mb-5 h-32" />
        ) : data.recent_orders.length === 0 ? (
          <p className="px-5 pb-5 text-sm text-muted">{t('shop_profile.no_orders')}</p>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full min-w-[640px] text-left text-sm">
              <thead className="table-head">
                <tr>
                  <th className="px-4 py-2">#</th>
                  <th className="px-4 py-2">{t('shop_profile.customer')}</th>
                  <th className="px-4 py-2">{t('shop_profile.author')}</th>
                  <th className="px-4 py-2">{t('orders.status')}</th>
                  <th className="px-4 py-2 text-right">{t('shop_profile.total')}</th>
                  <th className="px-4 py-2">{t('shop_profile.when')}</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-line">
                {data.recent_orders.map((order) => (
                  <tr key={order.id}>
                    <td className="px-4 py-2 tabular-nums">{order.number}</td>
                    <td className="px-4 py-2">{order.customer.name}</td>
                    <td className="px-4 py-2 text-muted">
                      {order.created_by.name} · {t(`orders.source_${order.source}`)}
                    </td>
                    <td className="px-4 py-2">{t(`orders.status_${order.status}`)}</td>
                    <td className="px-4 py-2 text-right font-medium tabular-nums">{money(order.total)}</td>
                    <td className="px-4 py-2 text-xs whitespace-nowrap text-muted">
                      {formatDateTime(order.created_at)}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Panel>

      <Panel title={t('shop_profile.staff')}>
        {!data ? (
          <Skeleton className="mx-5 mb-5 h-24" />
        ) : (
          <ul className="divide-y divide-line px-5 pb-3">
            {data.staff.map((member) => (
              <li key={member.id} className="flex flex-wrap items-center gap-x-3 gap-y-1 py-2 text-sm">
                <span className="min-w-0 flex-1">
                  <span className="font-medium">{member.name}</span>
                  <span className="ml-2 text-xs text-muted">@{member.username}</span>
                </span>
                <Badge tone={member.role === 'SHOP_ADMIN' ? 'info' : 'neutral'}>
                  {t(`roles.${member.role}`)}
                </Badge>
                {!member.is_active && <Badge tone="danger">{t('shop_profile.blocked')}</Badge>}
                {member.telegram_linked && <Badge tone="success">Telegram</Badge>}
                <span className="w-full text-xs text-muted sm:w-auto">
                  {t('shop_profile.last_login', { time: formatDateTime(member.last_login) })}
                </span>
              </li>
            ))}
          </ul>
        )}
      </Panel>

      <div className="flex flex-col gap-3">
        <h2 className="text-lg font-semibold">{t('shop_profile.activity')}</h2>
        {shopId && <AuditFeed params={{ shop: shopId }} showShop={false} />}
      </div>
    </div>
  )
}

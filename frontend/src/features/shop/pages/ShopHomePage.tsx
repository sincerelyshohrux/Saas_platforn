import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Link } from 'react-router'

import { useAuthStore } from '@/features/auth/store'
import { AddStockModal } from '@/features/products/components/StockModals'
import { StockLevel } from '@/features/products/components/StockLevel'
import { useCatalogStats, useProducts } from '@/features/products/hooks'
import type { Product } from '@/features/products/types'
import { OrderQueue } from '@/features/orders/components/OrderQueue'
import { DailyChartPanel, SourcesPanel } from '@/features/analytics/components/Panels'
import { useGeoStatus } from '@/features/agents/locationPing'
import { Button } from '@/shared/ui/Button'
import { EmptyState } from '@/shared/ui/EmptyState'
import { IconAlert, IconArrowRight, IconBox, IconLayers, IconWallet } from '@/shared/ui/icons'
import { PageHeader, Panel } from '@/shared/ui/PageHeader'
import { Segmented } from '@/shared/ui/Segmented'
import { Skeleton } from '@/shared/ui/Skeleton'
import { StatCard } from '@/shared/ui/StatCard'
import { formatMoney } from '@/shared/utils/money'
import { formatQuantity } from '@/shared/utils/quantity'
import { APP_TZ, dayjs, formatDateTime, todayInTashkent } from '@/shared/utils/date'
import { Alert } from '@/shared/ui/Alert'

type AttentionView = 'low' | 'out'

function RunningLow({ onReceive }: { onReceive: (product: Product) => void }) {
  const { t } = useTranslation()
  const [view, setView] = useState<AttentionView>('low')
  const products = useProducts({
    page: 1,
    page_size: 6,
    is_active: 'true',
    ordering: 'stock',
    ...(view === 'low' ? { low_stock: 'true' as const } : { in_stock: 'false' as const }),
  })

  return (
    <Panel
      title={t('shop_home.attention_title')}
      subtitle={t('shop_home.attention_subtitle')}
      action={
        <Segmented
          label={t('shop_home.attention_title')}
          value={view}
          onChange={setView}
          options={[
            { value: 'low', label: t('products.low_stock') },
            { value: 'out', label: t('products.out_of_stock') },
          ]}
        />
      }
    >
      {products.isPending ? (
        <div className="flex flex-col gap-3 px-5 pb-5">
          {Array.from({ length: 4 }, (_, index) => (
            <Skeleton key={index} className="h-11" />
          ))}
        </div>
      ) : products.data?.results.length ? (
        <ul className="divide-y divide-line">
          {products.data.results.map((product) => (
            <li key={product.id} className="flex items-center gap-4 px-5 py-3">
              <div className="min-w-0 flex-1">
                <p className="truncate text-sm font-medium">{product.name}</p>
                <p className="font-mono text-xs text-faint">{product.code}</p>
              </div>
              <div className="hidden w-40 sm:block">
                <StockLevel product={product} />
              </div>
              <Button size="sm" variant="secondary" onClick={() => onReceive(product)}>
                + {t('products.receive')}
              </Button>
            </li>
          ))}
        </ul>
      ) : (
        <EmptyState title={t('shop_home.attention_empty')} icon={<IconBox />} />
      )}
    </Panel>
  )
}

function GeoStatusNote() {
  const { t } = useTranslation()
  const status = useGeoStatus((state) => state.status)
  const lastSentAt = useGeoStatus((state) => state.lastSentAt)
  if (status === 'idle') return null
  return (
    <Alert tone={status === 'ok' ? 'success' : 'warning'}>
      {status === 'ok'
        ? t('agents.geo_ok', { time: lastSentAt ? formatDateTime(lastSentAt) : '' })
        : t(`agents.geo_${status}`)}
    </Alert>
  )
}

export default function ShopHomePage() {
  const { t } = useTranslation()
  const user = useAuthStore((state) => state.user)
  const isAdmin = user?.role === 'SHOP_ADMIN'
  const canEdit = isAdmin && !user?.subscription_read_only
  const stats = useCatalogStats(isAdmin)
  const [receiving, setReceiving] = useState<Product | null>(null)

  if (!isAdmin) {
    return (
      <div className="flex flex-col gap-6">
        <PageHeader title={user?.shop_name ?? ''} subtitle={t('shop_home.agent_subtitle')} />
        <GeoStatusNote />
        <Panel title={t('nav.products')}>
          <div className="px-5 pb-5">
            <Link
              to="/shop/products"
              className="inline-flex items-center gap-1 text-sm font-medium text-brand-600 dark:text-brand-300"
            >
              {t('shop_home.open_catalog')} <IconArrowRight size={14} />
            </Link>
          </div>
        </Panel>
      </div>
    )
  }

  return (
    <div className="flex flex-col gap-6">
      <PageHeader
        title={t('shop_home.dashboard_title')}
        subtitle={t('shop_home.subtitle')}
        actions={
          <Link
            to="/shop/products"
            className="inline-flex h-10 items-center gap-2 rounded-xl border border-line bg-field px-4 text-sm font-medium hover:bg-subtle"
          >
            <IconBox size={16} /> {t('nav.products')}
          </Link>
        }
      />

      <section className="grid grid-cols-2 gap-3 sm:gap-4 xl:grid-cols-4">
        <StatCard
          label={t('products.kpi_value')}
          value={stats.data ? formatMoney(stats.data.stock_value_at_cost) : '—'}
          loading={stats.isPending}
          icon={<IconWallet size={16} />}
        />
        <StatCard
          label={t('shop_home.kpi_products')}
          value={stats.data?.active_count ?? '—'}
          hint={
            stats.data
              ? t('shop_home.kpi_units', { units: formatQuantity(stats.data.units_in_stock) })
              : undefined
          }
          loading={stats.isPending}
          icon={<IconLayers size={16} />}
        />
        <StatCard
          label={t('products.kpi_low')}
          value={stats.data?.low_stock_count ?? '—'}
          tone={stats.data?.low_stock_count ? 'warning' : 'default'}
          loading={stats.isPending}
          icon={<IconAlert size={16} />}
        />
        <StatCard
          label={t('products.kpi_out')}
          value={stats.data?.out_of_stock_count ?? '—'}
          tone={stats.data?.out_of_stock_count ? 'danger' : 'default'}
          loading={stats.isPending}
          icon={<IconBox size={16} />}
        />
      </section>

      <div className="grid gap-4 xl:grid-cols-3">
        <div className="xl:col-span-2">
          <RunningLow onReceive={(product) => canEdit && setReceiving(product)} />
        </div>
        <OrderQueue />
      </div>

      <div className="grid gap-4 lg:grid-cols-2">
        <DailyChartPanel
          from={dayjs().tz(APP_TZ).subtract(29, 'day').format('YYYY-MM-DD')}
          to={todayInTashkent()}
          title={t('shop_home.sales_title')}
          subtitle={t('analytics.last_30_days')}
          action={
            <Link to="/shop/analytics" className="text-xs text-brand-600 hover:underline">
              {t('analytics.open')}
            </Link>
          }
        />
        <SourcesPanel />
      </div>

      <AddStockModal
        open={receiving !== null}
        initialProduct={receiving}
        onClose={() => setReceiving(null)}
      />
    </div>
  )
}

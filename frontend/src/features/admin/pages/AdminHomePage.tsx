import { useTranslation } from 'react-i18next'
import { Link } from 'react-router'

import { Badge } from '@/shared/ui/Badge'
import { EmptyState } from '@/shared/ui/EmptyState'
import { IconAlert, IconArrowRight, IconClock, IconStore, IconWallet } from '@/shared/ui/icons'
import { PageHeader, Panel } from '@/shared/ui/PageHeader'
import { Skeleton } from '@/shared/ui/Skeleton'
import { StatCard } from '@/shared/ui/StatCard'
import { formatDate } from '@/shared/utils/date'

import { useShopCount, useShops } from '../hooks'
import type { Shop } from '../types'

function ShopRow({ shop, right }: { shop: Shop; right: React.ReactNode }) {
  return (
    <li className="flex items-center gap-3 px-5 py-3">
      <span className="flex size-9 shrink-0 items-center justify-center rounded-xl border border-line bg-subtle text-xs font-semibold text-muted">
        {shop.name.slice(0, 2).toUpperCase()}
      </span>
      <div className="min-w-0 flex-1">
        <p className="truncate text-sm font-medium">{shop.name}</p>
        <p className="truncate text-xs text-faint">{shop.admin?.username ?? shop.slug}</p>
      </div>
      {right}
    </li>
  )
}

function ListSkeleton() {
  return (
    <div className="flex flex-col gap-3 px-5 pb-5">
      {Array.from({ length: 4 }, (_, index) => (
        <Skeleton key={index} className="h-10" />
      ))}
    </div>
  )
}

export default function AdminHomePage() {
  const { t } = useTranslation()
  const total = useShopCount({})
  const active = useShopCount({ is_active: 'true' })
  const blocked = useShopCount({ is_active: 'false' })
  const expiringCount = useShopCount({ subscription: 'expiring' })
  const expiring = useShops({ page: 1, page_size: 5, subscription: 'expiring', ordering: 'plan_expires_at' })
  const recent = useShops({ page: 1, page_size: 5, ordering: '-created_at' })

  return (
    <div className="flex flex-col gap-6">
      <PageHeader title={t('admin.overview_title')} subtitle={t('admin.home_subtitle')} />

      <section className="grid grid-cols-2 gap-3 sm:gap-4 xl:grid-cols-4">
        <StatCard
          label={t('admin.kpi_total')}
          value={total.data ?? '—'}
          loading={total.isPending}
          icon={<IconStore size={16} />}
        />
        <StatCard
          label={t('admin.kpi_active')}
          value={active.data ?? '—'}
          loading={active.isPending}
          icon={<IconWallet size={16} />}
        />
        <StatCard
          label={t('admin.kpi_blocked')}
          value={blocked.data ?? '—'}
          loading={blocked.isPending}
          tone={blocked.data ? 'danger' : 'default'}
          icon={<IconAlert size={16} />}
        />
        <StatCard
          label={t('admin.kpi_expiring')}
          value={expiringCount.data ?? '—'}
          loading={expiringCount.isPending}
          tone={expiringCount.data ? 'warning' : 'default'}
          icon={<IconClock size={16} />}
        />
      </section>

      <div className="grid gap-4 xl:grid-cols-3">
        <Panel
          className="xl:col-span-2"
          title={t('admin.revenue_title')}
          subtitle={t('admin.revenue_subtitle')}
        >
          <div className="relative mx-5 mb-5 h-56 overflow-hidden rounded-xl border border-dashed border-line">
            <div
              aria-hidden="true"
              className="absolute inset-0 opacity-60"
              style={{
                backgroundImage:
                  'linear-gradient(to right, var(--line) 1px, transparent 1px), linear-gradient(to bottom, var(--line) 1px, transparent 1px)',
                backgroundSize: '48px 40px',
              }}
            />
            <div className="relative flex h-full items-center justify-center px-6 text-center text-sm text-muted">
              {t('admin.revenue_soon')}
            </div>
          </div>
        </Panel>

        <Panel
          title={t('admin.expiring_title')}
          subtitle={t('admin.expiring_subtitle')}
          action={
            <Link
              to="/admin/shops?subscription=expiring"
              className="inline-flex items-center gap-1 text-xs font-medium text-brand-600 hover:underline dark:text-brand-300"
            >
              {t('admin.see_all')} <IconArrowRight size={14} />
            </Link>
          }
        >
          {expiring.isPending ? (
            <ListSkeleton />
          ) : expiring.data?.results.length ? (
            <ul className="divide-y divide-line">
              {expiring.data.results.map((shop) => (
                <ShopRow
                  key={shop.id}
                  shop={shop}
                  right={<Badge tone="warning">{t('shops.days_left', { count: shop.days_left ?? 0 })}</Badge>}
                />
              ))}
            </ul>
          ) : (
            <EmptyState title={t('admin.expiring_empty')} icon={<IconClock />} />
          )}
        </Panel>
      </div>

      <Panel
        title={t('admin.recent_title')}
        action={
          <Link
            to="/admin/shops"
            className="inline-flex items-center gap-1 text-xs font-medium text-brand-600 hover:underline dark:text-brand-300"
          >
            {t('admin.go_shops')} <IconArrowRight size={14} />
          </Link>
        }
      >
        {recent.isPending ? (
          <ListSkeleton />
        ) : recent.data?.results.length ? (
          <ul className="grid divide-y divide-line md:grid-cols-2 md:divide-y-0">
            {recent.data.results.map((shop) => (
              <ShopRow
                key={shop.id}
                shop={shop}
                right={
                  <div className="flex items-center gap-2">
                    <span className="hidden text-xs text-faint sm:inline">{formatDate(shop.created_at)}</span>
                    <Badge tone={shop.is_active ? 'success' : 'danger'} dot>
                      {shop.is_active ? t('shops.status_active') : t('shops.status_blocked')}
                    </Badge>
                  </div>
                }
              />
            ))}
          </ul>
        ) : (
          <EmptyState title={t('shops.empty_title')} icon={<IconStore />} />
        )}
      </Panel>
    </div>
  )
}

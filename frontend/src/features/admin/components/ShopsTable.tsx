import { useTranslation } from 'react-i18next'
import { Link } from 'react-router'

import { Badge } from '@/shared/ui/Badge'
import { Button } from '@/shared/ui/Button'
import { Skeleton } from '@/shared/ui/Skeleton'
import { formatDate } from '@/shared/utils/date'
import { formatPhone } from '@/shared/utils/phone'

import type { Shop, ShopOrdering, SubscriptionStatus } from '../types'

export type ShopAction = 'edit' | 'reset' | 'toggle' | 'subscription'

const SUB_TONE: Record<SubscriptionStatus, 'success' | 'warning' | 'danger' | 'info'> = {
  active: 'success',
  expiring: 'warning',
  expired: 'danger',
  unlimited: 'info',
}

type SortKey = 'name' | 'region' | 'plan_expires_at' | 'created_at'

function SortHeader({
  label,
  field,
  ordering,
  onSort,
}: {
  label: string
  field: SortKey
  ordering: ShopOrdering
  onSort: (ordering: ShopOrdering) => void
}) {
  const { t } = useTranslation()
  const active = ordering === field || ordering === `-${field}`
  const descending = ordering === `-${field}`
  const next = (active && !descending ? `-${field}` : field) as ShopOrdering
  return (
    <th
      scope="col"
      aria-sort={active ? (descending ? 'descending' : 'ascending') : 'none'}
      className="px-4 py-3"
    >
      <button
        type="button"
        onClick={() => onSort(next)}
        className="inline-flex items-center gap-1 font-semibold whitespace-nowrap hover:text-fg"
        aria-label={t('common.sort_by', { column: label })}
      >
        {label}
        <span aria-hidden="true" className="text-xs">
          {active ? (descending ? '▼' : '▲') : '↕'}
        </span>
      </button>
    </th>
  )
}

export function ShopsTable({
  shops,
  loading,
  ordering,
  onSort,
  onAction,
}: {
  shops: readonly Shop[]
  loading: boolean
  ordering: ShopOrdering
  onSort: (ordering: ShopOrdering) => void
  onAction: (action: ShopAction, shop: Shop) => void
}) {
  const { t } = useTranslation()

  return (
    <div className="overflow-x-auto">
      <table className="w-full min-w-[960px] text-left text-sm">
        <thead className="table-head">
          <tr>
            <SortHeader label={t('shops.col_name')} field="name" ordering={ordering} onSort={onSort} />
            <th scope="col" className="px-4 py-3 font-semibold">
              {t('shops.col_admin')}
            </th>
            <SortHeader label={t('shops.col_region')} field="region" ordering={ordering} onSort={onSort} />
            <th scope="col" className="px-4 py-3 font-semibold">
              {t('shops.col_phone')}
            </th>
            <SortHeader
              label={t('shops.col_subscription')}
              field="plan_expires_at"
              ordering={ordering}
              onSort={onSort}
            />
            <th scope="col" className="px-4 py-3 font-semibold">
              {t('shops.col_status')}
            </th>
            <SortHeader
              label={t('shops.col_created')}
              field="created_at"
              ordering={ordering}
              onSort={onSort}
            />
            <th scope="col" className="px-4 py-3 text-right font-semibold">
              {t('common.actions')}
            </th>
          </tr>
        </thead>
        <tbody className="divide-y divide-line">
          {loading
            ? Array.from({ length: 6 }, (_, index) => (
                <tr key={index}>
                  {Array.from({ length: 8 }, (__, cell) => (
                    <td key={cell} className="px-4 py-3">
                      <Skeleton className="h-5" />
                    </td>
                  ))}
                </tr>
              ))
            : shops.map((shop) => (
                <tr key={shop.id} className="align-top hover:bg-subtle">
                  <td className="px-4 py-3">
                    <Link
                      to={`/admin/shops/${shop.id}`}
                      className="font-medium text-brand-700 hover:underline dark:text-brand-300"
                    >
                      {shop.name}
                    </Link>
                    <p className="font-mono text-xs text-muted">{shop.slug}</p>
                  </td>
                  <td className="px-4 py-3">
                    {shop.admin ? (
                      <>
                        <p className="font-mono text-xs">{shop.admin.username}</p>
                        {shop.admin.must_change_password && (
                          <p className="mt-1 text-xs text-amber-700 dark:text-amber-300">
                            {t('shops.password_pending')}
                          </p>
                        )}
                      </>
                    ) : (
                      <span className="text-faint">{t('shops.no_admin')}</span>
                    )}
                  </td>
                  <td className="px-4 py-3">{shop.region ? t(`regions.${shop.region}`) : '—'}</td>
                  <td className="px-4 py-3 whitespace-nowrap">{formatPhone(shop.phone || null)}</td>
                  <td className="px-4 py-3">
                    <Badge tone={SUB_TONE[shop.subscription_status]}>
                      {t(`shops.sub_${shop.subscription_status}`)}
                    </Badge>
                    {shop.plan_expires_at && (
                      <p className="mt-1 text-xs whitespace-nowrap text-muted">
                        {formatDate(shop.plan_expires_at)}
                        {shop.subscription_status !== 'expired' &&
                          shop.days_left !== null &&
                          ` · ${t('shops.days_left', { count: shop.days_left })}`}
                      </p>
                    )}
                  </td>
                  <td className="px-4 py-3">
                    <Badge tone={shop.is_active ? 'success' : 'danger'}>
                      {shop.is_active ? t('shops.status_active') : t('shops.status_blocked')}
                    </Badge>
                  </td>
                  <td className="px-4 py-3 whitespace-nowrap">{formatDate(shop.created_at)}</td>
                  <td className="px-4 py-3">
                    <div className="flex justify-end gap-1">
                      <Button size="sm" variant="ghost" onClick={() => onAction('edit', shop)}>
                        {t('shops.edit')}
                      </Button>
                      <Button size="sm" variant="ghost" onClick={() => onAction('subscription', shop)}>
                        {t('shops.subscription')}
                      </Button>
                      <Button
                        size="sm"
                        variant="ghost"
                        onClick={() => onAction('reset', shop)}
                        disabled={!shop.admin}
                      >
                        {t('shops.reset_password')}
                      </Button>
                      <Button
                        size="sm"
                        variant={shop.is_active ? 'ghost' : 'secondary'}
                        className={shop.is_active ? 'text-red-600 dark:text-red-400' : undefined}
                        onClick={() => onAction('toggle', shop)}
                      >
                        {shop.is_active ? t('shops.block') : t('shops.unblock')}
                      </Button>
                    </div>
                  </td>
                </tr>
              ))}
        </tbody>
      </table>
    </div>
  )
}

import { useState } from 'react'
import { useTranslation } from 'react-i18next'

import { Alert } from '@/shared/ui/Alert'
import { Badge } from '@/shared/ui/Badge'
import { EmptyState } from '@/shared/ui/EmptyState'
import { IconTruck } from '@/shared/ui/icons'
import { Input } from '@/shared/ui/Input'
import { Skeleton } from '@/shared/ui/Skeleton'
import { formatDateTime, todayInTashkent } from '@/shared/utils/date'
import { formatMoney } from '@/shared/utils/money'
import { formatQuantity } from '@/shared/utils/quantity'

import { useDeliveryReport } from '../hooks'
import { formatKg } from '../navigation'
import type { CourierRole, ReportCourier } from '../types'

const ROLE_TONE: Record<CourierRole, 'info' | 'success' | 'warning'> = {
  DRIVER: 'info',
  AGENT: 'success',
  SHOP_ADMIN: 'warning',
}

/** Who delivered what: couriers (drivers, agents, the shop admin) for a date range; pick one to see the
 * products they delivered and their delivered orders. */
export function DeliveryReportTab() {
  const { t } = useTranslation()
  const today = todayInTashkent()
  const [dateFrom, setDateFrom] = useState(`${today.slice(0, 8)}01`)
  const [dateTo, setDateTo] = useState(today)
  const [picked, setPicked] = useState<string | null>(null)
  const range = { date_from: dateFrom, date_to: dateTo }
  const overview = useDeliveryReport(range)
  const couriers = overview.data?.couriers ?? []
  const courier = couriers.find((row) => row.id === picked) ?? couriers[0] ?? null
  const detail = useDeliveryReport({ ...range, courier: courier?.id ?? '' })

  return (
    <div className="flex flex-col gap-4 p-4" data-testid="delivery-report">
      <div className="flex flex-wrap items-end gap-3">
        <div className="w-40">
          <Input
            type="date"
            label={t('delivery.report_from')}
            value={dateFrom}
            max={dateTo}
            onChange={(e) => e.target.value && setDateFrom(e.target.value)}
          />
        </div>
        <div className="w-40">
          <Input
            type="date"
            label={t('delivery.report_to')}
            value={dateTo}
            min={dateFrom}
            onChange={(e) => e.target.value && setDateTo(e.target.value)}
          />
        </div>
        <p className="pb-2 text-xs text-faint">{t('delivery.report_hint')}</p>
      </div>

      {overview.isError ? (
        <Alert tone="error">{t('common.load_error')}</Alert>
      ) : overview.isPending ? (
        <Skeleton className="h-40" />
      ) : couriers.length === 0 ? (
        <EmptyState title={t('delivery.report_empty')} icon={<IconTruck />} />
      ) : (
        <>
          <CourierTable rows={couriers} selected={courier?.id ?? null} onPick={setPicked} />
          {courier && (
            <section className="grid gap-4 xl:grid-cols-2" data-testid="courier-detail">
              <div className="rounded-xl border border-line">
                <h3 className="border-b border-line px-4 py-3 text-sm font-semibold">
                  {t('delivery.report_products', { name: courier.name })}
                </h3>
                {detail.isPending ? (
                  <Skeleton className="m-4 h-24" />
                ) : (detail.data?.products ?? []).length === 0 ? (
                  <p className="px-4 py-6 text-sm text-faint">{t('delivery.report_no_products')}</p>
                ) : (
                  <table className="w-full text-left text-sm">
                    <thead className="table-head">
                      <tr>
                        <th className="px-4 py-2">{t('delivery.report_product')}</th>
                        <th className="px-4 py-2 text-right">{t('delivery.report_qty')}</th>
                        <th className="px-4 py-2 text-right">{t('delivery.report_amount')}</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-line">
                      {detail.data?.products.map((row) => (
                        <tr key={row.product_id} className="table-row">
                          <td className="px-4 py-2">
                            {row.product_name}
                            <span className="block text-xs text-faint">
                              {row.product_code} · {t('delivery.report_orders', { count: row.orders })}
                            </span>
                          </td>
                          <td className="px-4 py-2 text-right font-medium tabular-nums">
                            {formatQuantity(row.quantity, row.unit)}
                          </td>
                          <td className="px-4 py-2 text-right tabular-nums">{formatMoney(row.amount)}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                )}
              </div>
              <div className="rounded-xl border border-line">
                <h3 className="border-b border-line px-4 py-3 text-sm font-semibold">
                  {t('delivery.report_deliveries')}
                </h3>
                {detail.isPending ? (
                  <Skeleton className="m-4 h-24" />
                ) : (detail.data?.deliveries ?? []).length === 0 ? (
                  <p className="px-4 py-6 text-sm text-faint">{t('delivery.report_no_products')}</p>
                ) : (
                  <ul className="max-h-[420px] divide-y divide-line overflow-y-auto text-sm">
                    {detail.data?.deliveries.map((row) => (
                      <li key={row.id} className="flex items-center justify-between gap-3 px-4 py-2">
                        <span>
                          <span className="font-medium">{row.customer_name}</span>
                          <span className="block text-xs text-faint">
                            #{row.order_number} · {t('delivery.trip_short', { number: row.trip_number })} ·{' '}
                            {formatDateTime(row.completed_at)}
                          </span>
                        </span>
                        <span className="text-right tabular-nums">
                          {formatMoney(row.order_total)}
                          {Number(row.collected_amount) > 0 && (
                            <span className="block text-xs text-faint">
                              {t('delivery.report_cash', { amount: formatMoney(row.collected_amount) })}
                            </span>
                          )}
                        </span>
                      </li>
                    ))}
                  </ul>
                )}
              </div>
            </section>
          )}
        </>
      )}
    </div>
  )
}

function CourierTable({
  rows,
  selected,
  onPick,
}: {
  rows: ReportCourier[]
  selected: string | null
  onPick: (id: string) => void
}) {
  const { t } = useTranslation()
  return (
    <div className="overflow-x-auto rounded-xl border border-line">
      <table className="w-full min-w-[760px] text-left text-sm">
        <thead className="table-head">
          <tr>
            <th className="px-4 py-3">{t('delivery.courier')}</th>
            <th className="px-4 py-3 text-right">{t('delivery.report_trips')}</th>
            <th className="px-4 py-3 text-right">{t('delivery.report_delivered')}</th>
            <th className="px-4 py-3 text-right">{t('delivery.report_failed')}</th>
            <th className="px-4 py-3 text-right">{t('delivery.report_value')}</th>
            <th className="px-4 py-3 text-right">{t('delivery.report_collected')}</th>
            <th className="px-4 py-3 text-right">{t('delivery.report_weight')}</th>
          </tr>
        </thead>
        <tbody className="divide-y divide-line">
          {rows.map((row) => (
            <tr
              key={row.id}
              className={`table-row cursor-pointer ${row.id === selected ? 'bg-brand-500/10' : ''}`}
              onClick={() => onPick(row.id)}
              aria-selected={row.id === selected}
              data-testid="report-courier"
            >
              <td className="px-4 py-3">
                <span className="font-medium">{row.name}</span>{' '}
                <Badge tone={ROLE_TONE[row.role]}>{t(`roles.${row.role}`)}</Badge>
              </td>
              <td className="px-4 py-3 text-right tabular-nums">{row.trips}</td>
              <td className="px-4 py-3 text-right font-medium tabular-nums">{row.stops_delivered}</td>
              <td className="px-4 py-3 text-right tabular-nums">{row.stops_failed || '—'}</td>
              <td className="px-4 py-3 text-right tabular-nums">{formatMoney(row.delivered_total)}</td>
              <td className="px-4 py-3 text-right tabular-nums">{formatMoney(row.collected)}</td>
              <td className="px-4 py-3 text-right tabular-nums">{formatKg(row.delivered_kg)}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}

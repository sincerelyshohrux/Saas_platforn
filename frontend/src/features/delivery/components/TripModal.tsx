import { useState } from 'react'
import { useTranslation } from 'react-i18next'

import { toApiError } from '@/shared/api/errors'
import { errorMessage } from '@/shared/i18n'
import { Alert } from '@/shared/ui/Alert'
import { Badge } from '@/shared/ui/Badge'
import { Button } from '@/shared/ui/Button'
import { ConfirmDialog } from '@/shared/ui/ConfirmDialog'
import { Input } from '@/shared/ui/Input'
import { Modal } from '@/shared/ui/Modal'
import { Skeleton } from '@/shared/ui/Skeleton'
import { formatDate, formatDateTime } from '@/shared/utils/date'
import { compareMoney, formatMoney, parseMoneyInput } from '@/shared/utils/money'
import { formatPhone } from '@/shared/utils/phone'

import { useCashHandover, useReorder, useTrip, useTripAction } from '../hooks'
import { formatKg } from '../navigation'
import type { TripDetail } from '../types'
import { StopStatusBadge, TripStatusBadge } from './StatusBadges'

/** Admin view of one trip: stops in order (move up/down, auto order), cancel, cash handover. */
export function TripModal({
  tripId,
  onClose,
  onEdit,
}: {
  tripId: string | null
  onClose: () => void
  onEdit: (trip: TripDetail) => void
}) {
  return tripId ? <TripView key={tripId} tripId={tripId} onClose={onClose} onEdit={onEdit} /> : null
}

function TripView({
  tripId,
  onClose,
  onEdit,
}: {
  tripId: string
  onClose: () => void
  onEdit: (trip: TripDetail) => void
}) {
  const { t } = useTranslation()
  const query = useTrip(tripId)
  const action = useTripAction()
  const reorder = useReorder()
  const cash = useCashHandover()
  const [confirmCancel, setConfirmCancel] = useState(false)
  const [handed, setHanded] = useState('')
  const [cashNote, setCashNote] = useState('')
  const [error, setError] = useState<string | null>(null)
  const trip = query.data
  const planned = trip?.status === 'planned'

  async function run(promise: Promise<unknown>) {
    setError(null)
    try {
      await promise
    } catch (err) {
      const apiError = toApiError(err)
      setError(
        Object.values(apiError.fields).flat().join(' ') || errorMessage(apiError.code, apiError.message),
      )
    }
  }

  function move(index: number, delta: number) {
    if (!trip) return
    const ids = trip.stops.map((stop) => stop.id)
    const target = index + delta
    if (target < 0 || target >= ids.length) return
    ;[ids[index], ids[target]] = [ids[target] as string, ids[index] as string]
    void run(reorder.mutateAsync({ id: trip.id, stopIds: ids }))
  }

  const handedValue = handed.trim() ? parseMoneyInput(handed) : null

  return (
    <>
      <Modal
        open
        size="lg"
        title={trip ? t('delivery.trip_title', { number: trip.number }) : t('common.loading')}
        onClose={onClose}
        footer={
          trip &&
          planned && (
            <div className="flex w-full flex-wrap justify-between gap-2">
              <Button
                variant="ghost"
                className="text-red-600 dark:text-red-400"
                onClick={() => setConfirmCancel(true)}
              >
                {t('delivery.trip_cancel')}
              </Button>
              <div className="flex gap-2">
                <Button
                  variant="secondary"
                  loading={action.isPending}
                  onClick={() => void run(action.mutateAsync({ id: trip.id, action: 'auto-order' }))}
                >
                  {t('delivery.auto_order')}
                </Button>
                <Button onClick={() => onEdit(trip)}>{t('orders.edit')}</Button>
              </div>
            </div>
          )
        }
      >
        {!trip ? (
          <Skeleton className="h-64" />
        ) : (
          <div className="flex flex-col gap-4 text-sm" data-testid="trip-detail">
            {error && <Alert tone="error">{error}</Alert>}
            <div className="flex flex-wrap items-start justify-between gap-3">
              <div>
                <p className="font-semibold">
                  {trip.vehicle.name} · {trip.vehicle.plate_display}
                </p>
                <p className="text-xs text-faint">
                  {trip.driver.name} · {formatDate(trip.date)}
                  {trip.note && ` · ${trip.note}`}
                </p>
              </div>
              <TripStatusBadge status={trip.status} />
            </div>
            <dl className="grid grid-cols-2 gap-2 rounded-xl bg-subtle p-3 sm:grid-cols-4">
              <div>
                <dt className="text-xs text-muted">{t('delivery.progress')}</dt>
                <dd className="font-semibold tabular-nums">
                  {trip.stops_delivered}/{trip.stops_total}
                </dd>
              </div>
              <div>
                <dt className="text-xs text-muted">{t('delivery.weight')}</dt>
                <dd className="tabular-nums">
                  {formatKg(trip.delivered_kg)} / {formatKg(trip.planned_weight_kg)}
                </dd>
              </div>
              <div>
                <dt className="text-xs text-muted">{t('delivery.collected')}</dt>
                <dd className="font-semibold tabular-nums">{formatMoney(trip.collected)}</dd>
              </div>
              <div>
                <dt className="text-xs text-muted">{t('delivery.failed')}</dt>
                <dd className="tabular-nums">{trip.stops_failed}</dd>
              </div>
            </dl>

            <ol className="flex flex-col divide-y divide-line rounded-xl border border-line">
              {trip.stops.map((stop, index) => (
                <li key={stop.id} className="flex items-center gap-3 px-3 py-2">
                  <span className="flex size-7 shrink-0 items-center justify-center rounded-full bg-subtle text-xs font-semibold">
                    {stop.sequence}
                  </span>
                  <div className="min-w-0 flex-1">
                    <p className="font-medium">
                      #{stop.order_number} {stop.customer_name}{' '}
                      {stop.latitude === null && <Badge tone="warning">{t('delivery.no_location')}</Badge>}
                    </p>
                    <p className="truncate text-xs text-faint">
                      {[
                        stop.customer_phone && formatPhone(stop.customer_phone),
                        stop.address,
                        formatKg(stop.weight_kg),
                      ]
                        .filter(Boolean)
                        .join(' · ')}
                    </p>
                    {stop.status === 'delivered' && compareMoney(stop.collected_amount, '0') > 0 && (
                      <p className="text-xs text-emerald-600 dark:text-emerald-400">
                        {t('delivery.collected_n', { amount: formatMoney(stop.collected_amount) })}
                      </p>
                    )}
                    {stop.status === 'failed' && (
                      <p className="text-xs text-red-600 dark:text-red-400">
                        {t(`delivery.reason_${stop.failure_reason || 'other'}`)}
                        {stop.note && ` · ${stop.note}`}
                      </p>
                    )}
                  </div>
                  <span className="text-right text-xs tabular-nums">
                    {formatMoney(stop.amount_to_collect)}
                    {stop.completed_at && (
                      <span className="block text-faint">{formatDateTime(stop.completed_at)}</span>
                    )}
                  </span>
                  {planned ? (
                    <span className="flex flex-col">
                      <button
                        type="button"
                        className="px-1 text-muted hover:text-fg disabled:opacity-30"
                        aria-label={t('delivery.move_up')}
                        disabled={index === 0 || reorder.isPending}
                        onClick={() => move(index, -1)}
                      >
                        ▲
                      </button>
                      <button
                        type="button"
                        className="px-1 text-muted hover:text-fg disabled:opacity-30"
                        aria-label={t('delivery.move_down')}
                        disabled={index === trip.stops.length - 1 || reorder.isPending}
                        onClick={() => move(index, 1)}
                      >
                        ▼
                      </button>
                    </span>
                  ) : (
                    <StopStatusBadge status={stop.status} />
                  )}
                </li>
              ))}
            </ol>

            {trip.status === 'completed' &&
              (trip.cash_handed ? (
                <Alert tone={compareMoney(trip.cash_handed.difference, '0') === 0 ? 'success' : 'warning'}>
                  {t('delivery.cash_done', {
                    handed: formatMoney(trip.cash_handed.handed_amount),
                    expected: formatMoney(trip.cash_handed.expected_amount),
                    difference: formatMoney(trip.cash_handed.difference),
                  })}
                </Alert>
              ) : (
                <section
                  className="flex flex-col gap-2 rounded-xl border border-line p-3"
                  data-testid="cash-form"
                >
                  <p className="font-medium">
                    {t('delivery.cash_title', { amount: formatMoney(trip.collected) })}
                  </p>
                  <div className="grid gap-2 sm:grid-cols-[1fr_1fr_auto] sm:items-end">
                    <Input
                      label={t('delivery.cash_handed')}
                      inputMode="decimal"
                      placeholder={trip.collected.replace(/\.00$/, '')}
                      value={handed}
                      onChange={(event) => setHanded(event.target.value)}
                    />
                    <Input
                      label={t('delivery.note')}
                      value={cashNote}
                      onChange={(event) => setCashNote(event.target.value)}
                    />
                    <Button
                      loading={cash.isPending}
                      disabled={handedValue === null}
                      onClick={() =>
                        handedValue &&
                        void run(
                          cash.mutateAsync({
                            id: trip.id,
                            input: { handed_amount: handedValue, note: cashNote.trim() },
                          }),
                        )
                      }
                    >
                      {t('delivery.cash_accept')}
                    </Button>
                  </div>
                </section>
              ))}
          </div>
        )}
      </Modal>
      <ConfirmDialog
        open={confirmCancel}
        title={t('delivery.trip_cancel')}
        tone="danger"
        confirmLabel={t('delivery.trip_cancel')}
        pending={action.isPending}
        onClose={() => setConfirmCancel(false)}
        onConfirm={() =>
          trip &&
          void run(action.mutateAsync({ id: trip.id, action: 'cancel' })).then(() => setConfirmCancel(false))
        }
      >
        {t('delivery.trip_cancel_text')}
      </ConfirmDialog>
    </>
  )
}

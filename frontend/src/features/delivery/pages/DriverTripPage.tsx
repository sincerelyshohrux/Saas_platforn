import 'leaflet/dist/leaflet.css'

import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { CircleMarker, MapContainer, TileLayer, Tooltip } from 'react-leaflet'
import { Link, useLocation, useParams } from 'react-router'

import { BalanceBadge } from '@/features/customers/components/BalanceBadge'
import { toApiError } from '@/shared/api/errors'
import { useIdempotencyKey } from '@/shared/hooks/useIdempotencyKey'
import { errorMessage } from '@/shared/i18n'
import { Alert } from '@/shared/ui/Alert'
import { Badge } from '@/shared/ui/Badge'
import { Button } from '@/shared/ui/Button'
import { Input } from '@/shared/ui/Input'
import { Modal } from '@/shared/ui/Modal'
import { Select } from '@/shared/ui/Select'
import { Skeleton } from '@/shared/ui/Skeleton'
import { compareMoney, formatMoney, parseMoneyInput, subtractMoney } from '@/shared/utils/money'
import { formatPhone } from '@/shared/utils/phone'
import { formatQuantity } from '@/shared/utils/quantity'

import { arriveStop, deliverStop, failStop, setStopLocation, startTrip } from '../api'
import { StopStatusBadge, TripStatusBadge } from '../components/StatusBadges'
import { useDriverAction, useDriverTrip } from '../hooks'
import { courierBase, navigationLinks, STOP_COLOR } from '../navigation'
import { FAILURE_REASONS, type DriverStop, type DriverTripDetail, type FailureReason } from '../types'
import { GeoNote } from './DriverTripsPage'

/** A problem on the phone itself (no GPS fix), shown to the driver as-is. */
class DeviceError extends Error {}

/** Current GPS point (for proof of delivery / setting a customer's pin). */
function currentPosition(): Promise<{ latitude: string; longitude: string; accuracy: number } | null> {
  return new Promise((resolve) => {
    if (!('geolocation' in navigator)) {
      resolve(null)
      return
    }
    navigator.geolocation.getCurrentPosition(
      (position) =>
        resolve({
          latitude: position.coords.latitude.toFixed(6),
          longitude: position.coords.longitude.toFixed(6),
          accuracy: Math.round(position.coords.accuracy),
        }),
      () => resolve(null),
      { enableHighAccuracy: true, timeout: 15_000, maximumAge: 30_000 },
    )
  })
}

export default function DriverTripPage() {
  const { tripId = '' } = useParams()
  const base = courierBase(useLocation().pathname)
  const { t } = useTranslation()
  const query = useDriverTrip(tripId)
  const action = useDriverAction()
  // The error is shown next to the button that caused it (a stop card, or the trip header).
  const [error, setError] = useState<{ text: string; stopId: string | null } | null>(null)
  const [active, setActive] = useState<{ stop: DriverStop; mode: 'deliver' | 'fail' } | null>(null)
  const trip = query.data

  async function run(fn: () => Promise<unknown>, stopId: string | null = null) {
    setError(null)
    try {
      await action.mutateAsync(fn)
    } catch (err) {
      if (err instanceof DeviceError) {
        setError({ text: err.message, stopId })
        return
      }
      const apiError = toApiError(err)
      const text =
        Object.values(apiError.fields).flat().join(' ') || errorMessage(apiError.code, apiError.message)
      setError({ text, stopId })
    }
  }

  if (query.isError) return <Alert tone="error">{t('common.load_error')}</Alert>
  if (!trip) return <Skeleton className="h-96" />
  const open = trip.status === 'in_progress'

  return (
    <div className="flex flex-col gap-4 pb-8">
      <div className="flex items-center justify-between gap-3">
        <Link to={base.list} className="text-sm text-muted hover:text-fg">
          ← {t('driver.title')}
        </Link>
        <TripStatusBadge status={trip.status} />
      </div>
      <div>
        <h1 className="text-2xl font-semibold">{t('delivery.trip_short', { number: trip.number })}</h1>
        <p className="text-sm text-muted">
          {trip.vehicle_name} · <span className="font-mono">{trip.plate_number}</span> ·{' '}
          {t('driver.stops_done', { done: trip.stops_delivered, total: trip.stops_total })}
        </p>
      </div>
      <GeoNote />
      {error && !error.stopId && <Alert tone="error">{error.text}</Alert>}
      {trip.status === 'planned' && (
        <Button
          className="h-14 text-base"
          loading={action.isPending}
          onClick={() => void run(() => startTrip(trip.id))}
        >
          {t('driver.start')}
        </Button>
      )}
      {trip.status === 'completed' && <Alert tone="success">{t('driver.completed')}</Alert>}

      {trip.status !== 'completed' && <StopsMap trip={trip} />}

      <ol className="flex flex-col gap-3">
        {trip.stops.map((stop) => (
          <li key={stop.id} className="card flex flex-col gap-3 p-4" data-testid="driver-stop">
            <div className="flex items-start justify-between gap-3">
              <div className="flex items-start gap-3">
                <span
                  className="flex size-8 shrink-0 items-center justify-center rounded-full text-sm font-bold text-white"
                  style={{ background: STOP_COLOR[stop.status] }}
                >
                  {stop.sequence}
                </span>
                <div>
                  <p className="font-semibold">{stop.customer?.name ?? `#${stop.order_number}`}</p>
                  {stop.customer && (
                    <p className="text-sm text-muted">{stop.customer.address || t('driver.no_address')}</p>
                  )}
                </div>
              </div>
              <StopStatusBadge status={stop.status} />
            </div>

            {stop.customer && (
              <>
                <div className="flex flex-wrap gap-2">
                  {stop.customer.phone && (
                    <a
                      href={`tel:${stop.customer.phone}`}
                      className="inline-flex h-10 items-center rounded-xl border border-line px-3 text-sm font-medium"
                    >
                      📞 {formatPhone(stop.customer.phone)}
                    </a>
                  )}
                  {stop.customer.latitude && stop.customer.longitude ? (
                    navigationLinks(stop.customer.latitude, stop.customer.longitude).map((link) => (
                      <a
                        key={link.key}
                        href={link.href}
                        target="_blank"
                        rel="noreferrer"
                        className="inline-flex h-10 items-center rounded-xl border border-line px-3 text-sm font-medium"
                      >
                        {t(`driver.nav_${link.key}`)}
                      </a>
                    ))
                  ) : (
                    <Badge tone="warning">{t('delivery.no_location')}</Badge>
                  )}
                </div>
                <ul className="rounded-xl bg-subtle px-3 py-2 text-sm">
                  {stop.items.map((item, index) => (
                    <li key={index} className="flex justify-between gap-3">
                      <span>
                        {item.product_name}{' '}
                        {item.is_bonus && <Badge tone="success">{t('orders.bonus')}</Badge>}
                      </span>
                      <span className="tabular-nums">{formatQuantity(item.quantity, item.unit)}</span>
                    </li>
                  ))}
                </ul>
                <dl className="grid grid-cols-2 gap-2 text-sm">
                  <div>
                    <dt className="text-xs text-muted">{t('driver.to_collect')}</dt>
                    <dd className="text-lg font-semibold tabular-nums">
                      {formatMoney(stop.amount_to_collect)}
                    </dd>
                  </div>
                  <div>
                    <dt className="text-xs text-muted">{t('driver.customer_debt')}</dt>
                    <dd>
                      <BalanceBadge balance={stop.customer.balance} />
                    </dd>
                  </div>
                </dl>
              </>
            )}

            {stop.status === 'delivered' && compareMoney(stop.collected_amount, '0') > 0 && (
              <p className="text-sm text-emerald-600 dark:text-emerald-400">
                {t('delivery.collected_n', { amount: formatMoney(stop.collected_amount) })}
              </p>
            )}

            {error?.stopId === stop.id && <Alert tone="error">{error.text}</Alert>}
            {open && (stop.status === 'pending' || stop.status === 'arrived') && (
              <div className="grid grid-cols-2 gap-2">
                {stop.status === 'pending' && (
                  <Button
                    variant="secondary"
                    className="h-auto! min-h-12 py-2! leading-tight whitespace-normal!"
                    onClick={() => void run(() => arriveStop(stop.id), stop.id)}
                  >
                    {t('driver.arrived')}
                  </Button>
                )}
                {stop.customer && !stop.customer.latitude && (
                  <Button
                    variant="secondary"
                    className="h-auto! min-h-12 py-2! leading-tight whitespace-normal!"
                    onClick={() =>
                      void run(async () => {
                        const point = await currentPosition()
                        if (!point) throw new DeviceError(t('driver.no_gps'))
                        return setStopLocation(stop.id, point)
                      }, stop.id)
                    }
                  >
                    {t('driver.set_location')}
                  </Button>
                )}
                <Button
                  className="h-auto! min-h-12 py-2! leading-tight whitespace-normal!"
                  onClick={() => setActive({ stop, mode: 'deliver' })}
                >
                  {t('driver.delivered')}
                </Button>
                <Button
                  variant="danger"
                  className="h-auto! min-h-12 py-2! leading-tight whitespace-normal!"
                  onClick={() => setActive({ stop, mode: 'fail' })}
                >
                  {t('driver.failed')}
                </Button>
              </div>
            )}
          </li>
        ))}
      </ol>

      {active?.mode === 'deliver' && <DeliverModal stop={active.stop} onClose={() => setActive(null)} />}
      {active?.mode === 'fail' && <FailModal stop={active.stop} onClose={() => setActive(null)} />}
    </div>
  )
}

function StopsMap({ trip }: { trip: DriverTripDetail }) {
  const points = trip.stops.filter((stop) => stop.customer?.latitude && stop.customer.longitude)
  if (points.length === 0) return null
  const first = points[0]
  return (
    <div className="location-map card h-64 overflow-hidden">
      <MapContainer
        center={[Number(first?.customer?.latitude), Number(first?.customer?.longitude)]}
        zoom={12}
        className="size-full"
        bounds={
          points.length > 1
            ? points.map(
                (stop) =>
                  [Number(stop.customer?.latitude), Number(stop.customer?.longitude)] as [number, number],
              )
            : undefined
        }
      >
        <TileLayer
          attribution='&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a>'
          url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png"
        />
        {points.map((stop) => (
          <CircleMarker
            key={stop.id}
            center={[Number(stop.customer?.latitude), Number(stop.customer?.longitude)]}
            radius={11}
            pathOptions={{ color: '#ffffff', weight: 2, fillColor: STOP_COLOR[stop.status], fillOpacity: 1 }}
          >
            <Tooltip direction="center" permanent className="stop-number">
              {stop.sequence}
            </Tooltip>
          </CircleMarker>
        ))}
      </MapContainer>
    </div>
  )
}

function DeliverModal({ stop, onClose }: { stop: DriverStop; onClose: () => void }) {
  const { t } = useTranslation()
  const action = useDriverAction()
  const [key] = useIdempotencyKey()
  const [amount, setAmount] = useState(stop.amount_to_collect.replace(/\.00$/, ''))
  const [error, setError] = useState<string | null>(null)
  const parsed = amount.trim() === '' ? '0.00' : parseMoneyInput(amount)
  const tooMuch = parsed !== null && compareMoney(parsed, stop.amount_to_collect) > 0
  const remaining = parsed && !tooMuch ? subtractMoney(stop.amount_to_collect, parsed) : null

  async function submit() {
    if (parsed === null || tooMuch) return
    setError(null)
    try {
      await action.mutateAsync(async () => {
        const point = await currentPosition()
        return deliverStop(stop.id, { collected_amount: parsed, ...(point ?? {}) }, key)
      })
      onClose()
    } catch (err) {
      const apiError = toApiError(err)
      setError(
        Object.values(apiError.fields).flat().join(' ') || errorMessage(apiError.code, apiError.message),
      )
    }
  }

  return (
    <Modal
      open
      title={t('driver.deliver_title', { name: stop.customer?.name ?? `#${stop.order_number}` })}
      onClose={onClose}
      dismissible={!action.isPending}
      footer={
        <>
          <Button variant="secondary" onClick={onClose} disabled={action.isPending}>
            {t('common.cancel')}
          </Button>
          <Button
            onClick={() => void submit()}
            loading={action.isPending}
            disabled={parsed === null || tooMuch}
          >
            {t('driver.confirm_delivered')}
          </Button>
        </>
      }
    >
      <div className="flex flex-col gap-3 text-sm">
        {error && <Alert tone="error">{error}</Alert>}
        <p>{t('driver.to_collect_n', { amount: formatMoney(stop.amount_to_collect) })}</p>
        <Input
          label={t('driver.collected')}
          inputMode="decimal"
          value={amount}
          onChange={(event) => setAmount(event.target.value)}
          error={parsed === null ? t('products.v_price') : tooMuch ? t('driver.too_much') : undefined}
        />
        <div className="flex gap-2">
          <Button
            size="sm"
            variant="secondary"
            onClick={() => setAmount(stop.amount_to_collect.replace(/\.00$/, ''))}
          >
            {t('driver.all')}
          </Button>
          <Button size="sm" variant="secondary" onClick={() => setAmount('0')}>
            {t('driver.nothing')}
          </Button>
        </div>
        {remaining && compareMoney(remaining, '0') > 0 && (
          <p className="text-xs text-muted">
            {t('driver.remaining_debt', { amount: formatMoney(remaining) })}
          </p>
        )}
      </div>
    </Modal>
  )
}

function FailModal({ stop, onClose }: { stop: DriverStop; onClose: () => void }) {
  const { t } = useTranslation()
  const action = useDriverAction()
  const [reason, setReason] = useState<FailureReason>('absent')
  const [note, setNote] = useState('')
  const [error, setError] = useState<string | null>(null)

  async function submit() {
    setError(null)
    try {
      await action.mutateAsync(() => failStop(stop.id, { reason, note: note.trim() }))
      onClose()
    } catch (err) {
      const apiError = toApiError(err)
      setError(errorMessage(apiError.code, apiError.message))
    }
  }

  return (
    <Modal
      open
      title={t('driver.fail_title', { name: stop.customer?.name ?? `#${stop.order_number}` })}
      onClose={onClose}
      footer={
        <>
          <Button variant="secondary" onClick={onClose} disabled={action.isPending}>
            {t('common.cancel')}
          </Button>
          <Button variant="danger" onClick={() => void submit()} loading={action.isPending}>
            {t('driver.failed')}
          </Button>
        </>
      }
    >
      <div className="flex flex-col gap-3">
        {error && <Alert tone="error">{error}</Alert>}
        <Select
          label={t('driver.reason')}
          options={FAILURE_REASONS.map((value) => ({ value, label: t(`delivery.reason_${value}`) }))}
          value={reason}
          onChange={(event) => setReason(event.target.value as FailureReason)}
        />
        <Input
          label={t('delivery.note')}
          value={note}
          maxLength={300}
          onChange={(event) => setNote(event.target.value)}
        />
        <p className="text-xs text-muted">{t('driver.fail_hint')}</p>
      </div>
    </Modal>
  )
}

import { useMemo, useState } from 'react'
import { useTranslation } from 'react-i18next'

import { useAgents } from '@/features/agents/hooks'
import { useAuthStore } from '@/features/auth/store'
import { toApiError } from '@/shared/api/errors'
import { errorMessage } from '@/shared/i18n'
import { Alert } from '@/shared/ui/Alert'
import { Badge } from '@/shared/ui/Badge'
import { Button } from '@/shared/ui/Button'
import { Input } from '@/shared/ui/Input'
import { Modal } from '@/shared/ui/Modal'
import { Select } from '@/shared/ui/Select'
import { Skeleton } from '@/shared/ui/Skeleton'
import { todayInTashkent } from '@/shared/utils/date'
import { formatMoney } from '@/shared/utils/money'

import { useQueue, useSaveTrip, useVehicles } from '../hooks'
import { formatKg, loadPercent } from '../navigation'
import type { QueueOrder, TripDetail } from '../types'

/** New trip, or edit a planned one: date, vehicle (optional), courier and confirmed orders from the queue.
 * The courier can be a driver, an agent or the shop admin themself. */
export function TripPlannerModal({
  open,
  trip,
  onClose,
}: {
  open: boolean
  trip: TripDetail | null
  onClose: (id?: string) => void
}) {
  return open ? <Planner key={trip?.id ?? 'new'} trip={trip} onClose={onClose} /> : null
}

function Planner({ trip, onClose }: { trip: TripDetail | null; onClose: (id?: string) => void }) {
  const { t } = useTranslation()
  const vehicles = useVehicles()
  const drivers = useAgents({ page: 1, page_size: 100 }, 'drivers')
  const agents = useAgents({ page: 1, page_size: 100 }, 'agents')
  const me = useAuthStore((state) => state.user)
  const couriers = [
    ...(me ? [{ value: me.id, label: t('delivery.courier_me') }] : []),
    ...[
      ...(drivers.data?.results ?? []).map((user) => ({ user, role: t('roles.DRIVER') })),
      ...(agents.data?.results ?? []).map((user) => ({ user, role: t('roles.AGENT') })),
    ]
      .filter(({ user }) => user.is_active)
      .map(({ user, role }) => ({ value: user.id, label: `${user.full_name || user.username} · ${role}` })),
  ]
  const queue = useQueue(true)
  const save = useSaveTrip()
  const [date, setDate] = useState(trip?.date ?? todayInTashkent())
  const [vehicleId, setVehicleId] = useState(trip?.vehicle?.id ?? '')
  const [driverId, setDriverId] = useState(trip?.driver.id ?? '')
  const [note, setNote] = useState(trip?.note ?? '')
  const [selected, setSelected] = useState<ReadonlySet<string>>(
    new Set(trip?.stops.filter((stop) => stop.is_active).map((stop) => stop.order_id) ?? []),
  )
  const [errors, setErrors] = useState<Record<string, string>>({})
  const [formError, setFormError] = useState<string | null>(null)

  // Orders already on this trip are not in the queue: show them too when editing.
  const rows: QueueOrder[] = useMemo(() => {
    const own: QueueOrder[] = (trip?.stops ?? [])
      .filter((stop) => stop.is_active)
      .map((stop) => ({
        order_id: stop.order_id,
        number: stop.order_number,
        customer_id: stop.customer_id,
        customer_name: stop.customer_name,
        phone: stop.customer_phone,
        address: stop.address,
        region: '',
        latitude: stop.latitude,
        longitude: stop.longitude,
        has_location: stop.latitude !== null,
        total: stop.order_total,
        debt_amount: stop.amount_to_collect,
        weight_kg: stop.weight_kg,
        created_at: '',
      }))
    return [...own, ...(queue.data ?? [])]
  }, [trip, queue.data])

  const vehicle = vehicles.data?.find((item) => item.id === vehicleId)
  const plannedKg = rows
    .filter((row) => selected.has(row.order_id))
    .reduce((sum, row) => sum + Number(row.weight_kg), 0)
    .toFixed(3)
  const load = vehicle ? loadPercent(plannedKg, vehicle.capacity_kg) : null

  function onVehicle(id: string) {
    setVehicleId(id)
    const preset = vehicles.data?.find((item) => item.id === id)?.default_driver
    if (preset && !driverId) setDriverId(preset.id)
  }

  function toggle(id: string) {
    setSelected((current) => {
      const next = new Set(current)
      if (next.has(id)) next.delete(id)
      else next.add(id)
      return next
    })
  }

  async function submit() {
    const next: Record<string, string> = {}
    if (!driverId) next.driver_id = t('delivery.v_driver')
    if (selected.size === 0) next.order_ids = t('delivery.v_orders')
    setErrors(next)
    if (Object.keys(next).length > 0) return
    setFormError(null)
    try {
      const result = await save.mutateAsync({
        id: trip?.id ?? null,
        input: {
          date,
          vehicle_id: vehicleId || null,
          driver_id: driverId,
          order_ids: [...selected],
          note: note.trim(),
        },
      })
      onClose(result.id)
    } catch (error) {
      const apiError = toApiError(error)
      const details = Object.values(apiError.fields).flat()
      setFormError(details.length ? details.join(' · ') : errorMessage(apiError.code, apiError.message))
    }
  }

  return (
    <Modal
      open
      size="lg"
      title={trip ? t('delivery.trip_edit', { number: trip.number }) : t('delivery.trip_new')}
      onClose={() => onClose()}
      dismissible={!save.isPending}
      footer={
        <>
          <Button variant="secondary" onClick={() => onClose()} disabled={save.isPending}>
            {t('common.cancel')}
          </Button>
          <Button onClick={() => void submit()} loading={save.isPending}>
            {t('delivery.trip_save', { count: selected.size })}
          </Button>
        </>
      }
    >
      <div className="flex flex-col gap-4 text-sm">
        {formError && <Alert tone="error">{formError}</Alert>}
        <div className="grid gap-3 sm:grid-cols-3">
          <Input
            type="date"
            label={t('delivery.date')}
            value={date}
            onChange={(event) => setDate(event.target.value)}
          />
          <Select
            label={t('delivery.vehicle')}
            options={[
              { value: '', label: t('delivery.own_transport') },
              ...(vehicles.data ?? [])
                .filter((item) => item.is_active)
                .map((item) => ({ value: item.id, label: `${item.name} · ${item.plate_display}` })),
            ]}
            value={vehicleId}
            error={errors.vehicle_id}
            onChange={(event) => onVehicle(event.target.value)}
          />
          <Select
            label={t('delivery.courier')}
            placeholder={t('delivery.choose')}
            options={couriers}
            value={driverId}
            error={errors.driver_id}
            onChange={(event) => setDriverId(event.target.value)}
          />
        </div>
        <div
          className="flex flex-wrap items-center justify-between gap-2 rounded-xl bg-subtle px-3 py-2"
          data-testid="trip-load"
        >
          <span>
            {t('delivery.selected_orders', { count: selected.size })} · {formatKg(plannedKg)}
            {vehicle?.capacity_kg && ` / ${formatKg(vehicle.capacity_kg)}`}
          </span>
          {load !== null && (
            <Badge tone={load > 100 ? 'danger' : load > 85 ? 'warning' : 'success'}>
              {load > 100 ? t('delivery.overload', { percent: load }) : `${load}%`}
            </Badge>
          )}
        </div>
        {errors.order_ids && <p className="text-xs text-red-500">{errors.order_ids}</p>}
        <div className="max-h-72 overflow-y-auto rounded-xl border border-line">
          {queue.isPending ? (
            <Skeleton className="m-3 h-24" />
          ) : rows.length === 0 ? (
            <p className="p-4 text-center text-muted">{t('delivery.queue_empty')}</p>
          ) : (
            <ul className="divide-y divide-line">
              {rows.map((row) => (
                <li key={row.order_id}>
                  <label className="flex cursor-pointer items-center gap-3 px-3 py-2 hover:bg-subtle">
                    <input
                      type="checkbox"
                      className="size-4"
                      checked={selected.has(row.order_id)}
                      onChange={() => toggle(row.order_id)}
                    />
                    <span className="min-w-0 flex-1">
                      <span className="font-medium">#{row.number}</span> {row.customer_name}
                      <span className="block truncate text-xs text-faint">{row.address || row.phone}</span>
                    </span>
                    {!row.has_location && <Badge tone="warning">{t('delivery.no_location')}</Badge>}
                    <span className="text-right text-xs whitespace-nowrap tabular-nums">
                      {formatKg(row.weight_kg)}
                      <span className="block text-faint">{formatMoney(row.total)}</span>
                    </span>
                  </label>
                </li>
              ))}
            </ul>
          )}
        </div>
        <Input
          label={t('delivery.note')}
          value={note}
          maxLength={300}
          onChange={(event) => setNote(event.target.value)}
        />
      </div>
    </Modal>
  )
}

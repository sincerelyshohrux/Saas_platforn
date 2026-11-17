import { useState } from 'react'
import { useTranslation } from 'react-i18next'

import { AgentFormModal, AgentResetModal } from '@/features/agents/components/AgentModals'
import { useAgents, useToggleAgent } from '@/features/agents/hooks'
import type { Agent } from '@/features/agents/types'
import { useAuthStore } from '@/features/auth/store'
import { Alert } from '@/shared/ui/Alert'
import { Badge } from '@/shared/ui/Badge'
import { Button } from '@/shared/ui/Button'
import { EmptyState } from '@/shared/ui/EmptyState'
import { IconPlus, IconTruck } from '@/shared/ui/icons'
import { Input } from '@/shared/ui/Input'
import { PageHeader } from '@/shared/ui/PageHeader'
import { Segmented } from '@/shared/ui/Segmented'
import { Skeleton } from '@/shared/ui/Skeleton'
import { StatCard } from '@/shared/ui/StatCard'
import { formatDate, todayInTashkent } from '@/shared/utils/date'
import { formatMoney } from '@/shared/utils/money'
import { formatPhone } from '@/shared/utils/phone'

import { DeliveryMap } from '../components/DeliveryMap'
import { DeliveryReportTab } from '../components/DeliveryReport'
import { TripStatusBadge } from '../components/StatusBadges'
import { TripModal } from '../components/TripModal'
import { TripPlannerModal } from '../components/TripPlannerModal'
import { VehicleModal } from '../components/VehicleModal'
import { useLive, useQueue, useSaveVehicle, useTrack, useTrips, useVehicles } from '../hooks'
import { formatKg } from '../navigation'
import type { Trip, TripDetail, Vehicle } from '../types'

type Tab = 'map' | 'trips' | 'report' | 'vehicles' | 'drivers'

export default function DeliveryPage() {
  const { t } = useTranslation()
  const readOnly = useAuthStore((state) => Boolean(state.user?.subscription_read_only))
  const [tab, setTab] = useState<Tab>('map')
  const [date, setDate] = useState(todayInTashkent())
  const [planner, setPlanner] = useState<{ trip: TripDetail | null } | null>(null)
  const [openTrip, setOpenTrip] = useState<string | null>(null)
  const live = useLive(date)
  const queue = useQueue()
  const trips = live.data?.trips ?? []
  const plannedKg = trips.reduce((sum, trip) => sum + Number(trip.planned_weight_kg), 0)
  const deliveredKg = trips.reduce((sum, trip) => sum + Number(trip.delivered_kg), 0)
  const stopsTotal = trips.reduce((sum, trip) => sum + trip.stops_total, 0)
  const stopsDone = trips.reduce((sum, trip) => sum + trip.stops_delivered, 0)

  return (
    <div className="flex flex-col gap-6">
      <PageHeader
        title={t('delivery.title')}
        subtitle={t('delivery.subtitle')}
        actions={
          <>
            <div className="w-40">
              <Input
                type="date"
                aria-label={t('delivery.date')}
                value={date}
                onChange={(e) => e.target.value && setDate(e.target.value)}
              />
            </div>
            {!readOnly && (
              <Button onClick={() => setPlanner({ trip: null })}>
                <IconPlus size={16} /> {t('delivery.trip_new')}
              </Button>
            )}
          </>
        }
      />

      <section className="grid grid-cols-2 gap-3 sm:gap-4 xl:grid-cols-4">
        <StatCard
          label={t('delivery.kpi_queue')}
          value={queue.data?.length ?? '—'}
          hint={t('delivery.kpi_queue_hint')}
          loading={queue.isPending}
          icon={<IconTruck size={16} />}
        />
        <StatCard
          label={t('delivery.kpi_trips')}
          value={live.data ? trips.length : '—'}
          loading={live.isPending}
          icon={<IconTruck size={16} />}
        />
        <StatCard
          label={t('delivery.kpi_stops')}
          value={live.data ? `${stopsDone}/${stopsTotal}` : '—'}
          loading={live.isPending}
          icon={<IconTruck size={16} />}
        />
        <StatCard
          label={t('delivery.kpi_weight')}
          value={live.data ? `${formatKg(deliveredKg.toFixed(3))}` : '—'}
          hint={
            live.data ? t('delivery.kpi_weight_hint', { planned: formatKg(plannedKg.toFixed(3)) }) : undefined
          }
          loading={live.isPending}
          icon={<IconTruck size={16} />}
        />
      </section>

      <section className="card overflow-hidden">
        <div className="border-b border-line px-4 py-3">
          <Segmented
            label={t('delivery.title')}
            value={tab}
            onChange={setTab}
            options={[
              { value: 'map', label: t('delivery.tab_map') },
              { value: 'trips', label: t('delivery.tab_trips') },
              { value: 'report', label: t('delivery.tab_report') },
              { value: 'vehicles', label: t('delivery.tab_vehicles') },
              { value: 'drivers', label: t('delivery.tab_drivers') },
            ]}
          />
        </div>
        {tab === 'map' && <MapTab date={date} onOpen={setOpenTrip} />}
        {tab === 'trips' && <TripsTab date={date} onOpen={setOpenTrip} />}
        {tab === 'report' && <DeliveryReportTab />}
        {tab === 'vehicles' && <VehiclesTab readOnly={readOnly} />}
        {tab === 'drivers' && <DriversTab readOnly={readOnly} />}
      </section>

      <TripPlannerModal
        open={planner !== null}
        trip={planner?.trip ?? null}
        onClose={(id) => {
          setPlanner(null)
          if (id) setOpenTrip(id)
        }}
      />
      <TripModal
        tripId={openTrip}
        onClose={() => setOpenTrip(null)}
        onEdit={(trip) => {
          setOpenTrip(null)
          setPlanner({ trip })
        }}
      />
    </div>
  )
}

function Progress({ trip }: { trip: Trip }) {
  const percent = trip.stops_total ? Math.round((trip.stops_delivered * 100) / trip.stops_total) : 0
  return (
    <div className="flex flex-col gap-1">
      <div className="h-1.5 overflow-hidden rounded-full bg-subtle" aria-hidden="true">
        <div className="h-full rounded-full bg-emerald-500" style={{ width: `${percent}%` }} />
      </div>
      <span className="text-xs text-muted tabular-nums">
        {trip.stops_delivered}/{trip.stops_total} · {formatKg(trip.delivered_kg)} /{' '}
        {formatKg(trip.planned_weight_kg)}
      </span>
    </div>
  )
}

function MapTab({ date, onOpen }: { date: string; onOpen: (id: string) => void }) {
  const { t } = useTranslation()
  const live = useLive(date)
  const [selected, setSelected] = useState<string | null>(null)
  const track = useTrack(selected)
  const trips = live.data?.trips ?? []
  return (
    <div className="grid lg:grid-cols-[300px_minmax(0,1fr)]">
      <aside className="flex max-h-[62vh] flex-col gap-2 overflow-y-auto border-b border-line p-3 lg:border-r lg:border-b-0">
        {live.isPending ? (
          <Skeleton className="h-32" />
        ) : trips.length === 0 ? (
          <p className="p-4 text-center text-sm text-muted">{t('delivery.no_trips')}</p>
        ) : (
          trips.map((trip) => (
            <div
              key={trip.id}
              className={`flex flex-col gap-2 rounded-xl border p-3 text-sm transition ${selected === trip.id ? 'border-brand-500 bg-brand-500/10' : 'border-line'}`}
            >
              <button
                type="button"
                onClick={() => setSelected(selected === trip.id ? null : trip.id)}
                className="flex flex-col gap-2 text-left"
                aria-pressed={selected === trip.id}
              >
                <span className="flex items-center justify-between gap-2">
                  <span className="font-semibold">
                    {t('delivery.trip_short', { number: trip.number })} ·{' '}
                    {trip.vehicle?.name ?? t('delivery.own_transport')}
                  </span>
                  <TripStatusBadge status={trip.status} />
                </span>
                <span className="text-xs text-faint">
                  {trip.driver.name}
                  {trip.vehicle && ` · ${trip.vehicle.plate_display}`}
                </span>
                <Progress trip={trip} />
              </button>
              <button
                type="button"
                className="self-start text-xs text-brand-600 hover:underline"
                onClick={() => onOpen(trip.id)}
              >
                {t('delivery.open_trip')}
              </button>
            </div>
          ))
        )}
      </aside>
      <DeliveryMap data={live.data} selectedTripId={selected} track={selected ? (track.data ?? []) : []} />
    </div>
  )
}

function TripsTab({ date, onOpen }: { date: string; onOpen: (id: string) => void }) {
  const { t } = useTranslation()
  const trips = useTrips({ date })
  const rows = trips.data?.results ?? []
  if (trips.isPending) return <Skeleton className="m-5 h-40" />
  if (rows.length === 0)
    return (
      <EmptyState title={t('delivery.no_trips')} text={t('delivery.no_trips_hint')} icon={<IconTruck />} />
    )
  return (
    <div className="overflow-x-auto">
      <table className="w-full min-w-[820px] text-left text-sm">
        <thead className="table-head">
          <tr>
            <th className="px-4 py-3">№</th>
            <th className="px-4 py-3">{t('delivery.vehicle')}</th>
            <th className="px-4 py-3">{t('delivery.driver')}</th>
            <th className="px-4 py-3">{t('delivery.progress')}</th>
            <th className="px-4 py-3 text-right">{t('delivery.collected')}</th>
            <th className="px-4 py-3">{t('orders.status')}</th>
          </tr>
        </thead>
        <tbody className="divide-y divide-line">
          {rows.map((trip) => (
            <tr key={trip.id} className="table-row cursor-pointer" onClick={() => onOpen(trip.id)}>
              <td className="px-4 py-3 font-semibold">
                #{trip.number}
                <span className="block text-xs font-normal text-faint">{formatDate(trip.date)}</span>
              </td>
              <td className="px-4 py-3">
                {trip.vehicle?.name ?? t('delivery.own_transport')}
                {trip.vehicle && (
                  <span className="block text-xs text-faint">{trip.vehicle.plate_display}</span>
                )}
              </td>
              <td className="px-4 py-3">
                {trip.driver.name}
                <span className="block text-xs text-faint">{t(`roles.${trip.driver.role}`)}</span>
              </td>
              <td className="w-56 px-4 py-3">
                <Progress trip={trip} />
              </td>
              <td className="px-4 py-3 text-right tabular-nums">
                {formatMoney(trip.collected)}
                {trip.cash_handed && (
                  <span className="block text-xs text-emerald-600">{t('delivery.cash_ok')}</span>
                )}
              </td>
              <td className="px-4 py-3">
                <TripStatusBadge status={trip.status} />
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}

function VehiclesTab({ readOnly }: { readOnly: boolean }) {
  const { t } = useTranslation()
  const vehicles = useVehicles()
  const save = useSaveVehicle()
  const [form, setForm] = useState<{ vehicle: Vehicle | null } | null>(null)
  const rows = vehicles.data ?? []
  return (
    <div className="flex flex-col">
      {!readOnly && (
        <div className="flex justify-end border-b border-line px-4 py-3">
          <Button size="sm" onClick={() => setForm({ vehicle: null })}>
            <IconPlus size={14} /> {t('delivery.vehicle_new')}
          </Button>
        </div>
      )}
      {vehicles.isPending ? (
        <Skeleton className="m-5 h-32" />
      ) : rows.length === 0 ? (
        <EmptyState title={t('delivery.no_vehicles')} icon={<IconTruck />} />
      ) : (
        <div className="overflow-x-auto">
          <table className="w-full min-w-[720px] text-left text-sm">
            <thead className="table-head">
              <tr>
                <th className="px-4 py-3">{t('delivery.plate')}</th>
                <th className="px-4 py-3">{t('delivery.vehicle_name')}</th>
                <th className="px-4 py-3">{t('delivery.kind')}</th>
                <th className="px-4 py-3 text-right">{t('delivery.capacity')}</th>
                <th className="px-4 py-3">{t('delivery.default_driver')}</th>
                <th className="px-4 py-3 text-right">{t('common.actions')}</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-line">
              {rows.map((vehicle) => (
                <tr key={vehicle.id} className={vehicle.is_active ? 'table-row' : 'table-row opacity-60'}>
                  <td className="px-4 py-3">
                    <span className="rounded-md border border-line bg-field px-2 py-0.5 font-mono text-xs font-semibold tracking-wider whitespace-nowrap">
                      {vehicle.plate_display}
                    </span>
                  </td>
                  <td className="px-4 py-3 font-medium">{vehicle.name}</td>
                  <td className="px-4 py-3 text-muted">{t(`delivery.kind_${vehicle.kind}`)}</td>
                  <td className="px-4 py-3 text-right tabular-nums">
                    {vehicle.capacity_kg ? formatKg(vehicle.capacity_kg) : '—'}
                  </td>
                  <td className="px-4 py-3 text-muted">{vehicle.default_driver?.name ?? '—'}</td>
                  <td className="px-4 py-3">
                    {!readOnly && (
                      <div className="flex justify-end gap-1">
                        <Button size="sm" variant="secondary" onClick={() => setForm({ vehicle })}>
                          {t('products.edit')}
                        </Button>
                        <Button
                          size="sm"
                          variant="ghost"
                          onClick={() =>
                            void save
                              .mutateAsync({ id: vehicle.id, input: { is_active: !vehicle.is_active } })
                              .catch(() => undefined)
                          }
                        >
                          {vehicle.is_active ? t('products.deactivate') : t('products.activate')}
                        </Button>
                      </div>
                    )}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
      <VehicleModal open={form !== null} vehicle={form?.vehicle ?? null} onClose={() => setForm(null)} />
    </div>
  )
}

function DriversTab({ readOnly }: { readOnly: boolean }) {
  const { t } = useTranslation()
  const drivers = useAgents({ page: 1, page_size: 100 }, 'drivers')
  const toggle = useToggleAgent('drivers')
  const [form, setForm] = useState<{ agent: Agent | null } | null>(null)
  const [resetting, setResetting] = useState<Agent | null>(null)
  const [error, setError] = useState<string | null>(null)
  const rows = drivers.data?.results ?? []
  return (
    <div className="flex flex-col">
      {!readOnly && (
        <div className="flex justify-end border-b border-line px-4 py-3">
          <Button size="sm" onClick={() => setForm({ agent: null })}>
            <IconPlus size={14} /> {t('delivery.driver_new')}
          </Button>
        </div>
      )}
      {error && (
        <div className="px-4 pt-3">
          <Alert tone="error">{error}</Alert>
        </div>
      )}
      {drivers.isPending ? (
        <Skeleton className="m-5 h-32" />
      ) : rows.length === 0 ? (
        <EmptyState
          title={t('delivery.no_drivers')}
          text={t('delivery.no_drivers_hint')}
          icon={<IconTruck />}
        />
      ) : (
        <ul className="divide-y divide-line">
          {rows.map((driver) => (
            <li
              key={driver.id}
              className={`flex flex-wrap items-center gap-3 px-4 py-3 ${driver.is_active ? '' : 'opacity-60'}`}
            >
              <div className="min-w-0 flex-1">
                <p className="font-medium">{driver.full_name || driver.username}</p>
                <p className="text-xs text-faint">
                  {driver.username} · {formatPhone(driver.phone || null)}
                </p>
              </div>
              {!driver.is_active && <Badge tone="danger">{t('agents.status_blocked')}</Badge>}
              {!readOnly && (
                <div className="flex gap-1">
                  <Button size="sm" variant="secondary" onClick={() => setForm({ agent: driver })}>
                    {t('products.edit')}
                  </Button>
                  <Button size="sm" variant="ghost" onClick={() => setResetting(driver)}>
                    {t('agents.reset')}
                  </Button>
                  <Button
                    size="sm"
                    variant="ghost"
                    onClick={() => {
                      setError(null)
                      toggle.mutateAsync(driver.id).catch(() => setError(t('common.load_error')))
                    }}
                  >
                    {driver.is_active ? t('agents.block') : t('agents.unblock')}
                  </Button>
                </div>
              )}
            </li>
          ))}
        </ul>
      )}
      <AgentFormModal
        base="drivers"
        open={form !== null}
        agent={form?.agent ?? null}
        onClose={() => setForm(null)}
      />
      <AgentResetModal base="drivers" agent={resetting} onClose={() => setResetting(null)} />
    </div>
  )
}

import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Link, useLocation } from 'react-router'

import { useGeoStatus } from '@/features/agents/locationPing'
import { Alert } from '@/shared/ui/Alert'
import { EmptyState } from '@/shared/ui/EmptyState'
import { IconTruck } from '@/shared/ui/icons'
import { Input } from '@/shared/ui/Input'
import { PageHeader } from '@/shared/ui/PageHeader'
import { Skeleton } from '@/shared/ui/Skeleton'
import { formatDateTime, todayInTashkent } from '@/shared/utils/date'

import { TripStatusBadge } from '../components/StatusBadges'
import { useDriverTrips } from '../hooks'
import { courierBase } from '../navigation'

export function GeoNote() {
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

/** Driver home: the trips of a day (today by default), big tappable cards. */
export default function DriverTripsPage() {
  const { t } = useTranslation()
  const base = courierBase(useLocation().pathname)
  const [date, setDate] = useState(todayInTashkent())
  const trips = useDriverTrips(date)
  const rows = trips.data ?? []

  return (
    <div className="flex flex-col gap-4">
      <PageHeader
        title={t('driver.title')}
        subtitle={t('driver.subtitle')}
        actions={
          <div className="w-40">
            <Input
              type="date"
              aria-label={t('delivery.date')}
              value={date}
              onChange={(e) => e.target.value && setDate(e.target.value)}
            />
          </div>
        }
      />
      <GeoNote />
      {trips.isError ? (
        <Alert tone="error">{t('common.load_error')}</Alert>
      ) : trips.isPending ? (
        <Skeleton className="h-32" />
      ) : rows.length === 0 ? (
        <EmptyState title={t('driver.no_trips')} icon={<IconTruck />} />
      ) : (
        <ul className="flex flex-col gap-3">
          {rows.map((trip) => (
            <li key={trip.id}>
              <Link
                to={base.trip(trip.id)}
                className="card flex flex-col gap-2 p-4 active:scale-[0.99]"
                data-testid="driver-trip"
              >
                <span className="flex items-center justify-between gap-2">
                  <span className="text-lg font-semibold">
                    {t('delivery.trip_short', { number: trip.number })}
                  </span>
                  <TripStatusBadge status={trip.status} />
                </span>
                <span className="text-sm text-muted">
                  {trip.vehicle_name ? (
                    <>
                      {trip.vehicle_name} · <span className="font-mono">{trip.plate_number}</span>
                    </>
                  ) : (
                    t('delivery.own_transport')
                  )}
                </span>
                <span className="text-sm">
                  {t('driver.stops_done', { done: trip.stops_delivered, total: trip.stops_total })}
                </span>
                {trip.note && <span className="text-xs text-faint">{trip.note}</span>}
              </Link>
            </li>
          ))}
        </ul>
      )}
    </div>
  )
}

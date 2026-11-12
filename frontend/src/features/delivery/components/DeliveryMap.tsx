import 'leaflet/dist/leaflet.css'

import { useEffect } from 'react'
import { useTranslation } from 'react-i18next'
import { CircleMarker, MapContainer, Polyline, TileLayer, Tooltip, useMap } from 'react-leaflet'

import { formatDateTime } from '@/shared/utils/date'
import { TASHKENT_CENTER } from '@/shared/utils/geo'

import type { LiveData, StopStatus, TrackPoint } from '../types'
import { STOP_COLOR } from '../navigation'

type LatLng = [number, number]

function Fit({ points, fitKey }: { points: LatLng[]; fitKey: string }) {
  const map = useMap()
  useEffect(() => {
    const timer = setTimeout(() => map.invalidateSize(), 150)
    if (points.length > 0) {
      const lats = points.map((point) => point[0])
      const lngs = points.map((point) => point[1])
      map.fitBounds(
        [
          [Math.min(...lats), Math.min(...lngs)],
          [Math.max(...lats), Math.max(...lngs)],
        ],
        { padding: [40, 40], maxZoom: 15, animate: false },
      )
    }
    return () => clearTimeout(timer)
    // Re-fit when the selection changes, not on every 15 s refresh.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [map, fitKey])
  return null
}

const STATUSES: readonly StopStatus[] = ['pending', 'arrived', 'delivered', 'failed']

/** Vehicles (last driver position), stops coloured by status, the selected trip's driven route. */
export function DeliveryMap({
  data,
  selectedTripId,
  track,
}: {
  data: LiveData | undefined
  selectedTripId: string | null
  track: readonly TrackPoint[]
}) {
  const { t } = useTranslation()
  const stops = (data?.stops ?? []).filter(
    (stop) => stop.latitude !== null && (!selectedTripId || stop.trip_id === selectedTripId),
  )
  const vehicles = (data?.vehicles ?? []).filter((v) => !selectedTripId || v.trip_id === selectedTripId)
  const line: LatLng[] = track.map((point) => [Number(point.latitude), Number(point.longitude)])
  const points: LatLng[] = [
    ...stops.map((stop): LatLng => [Number(stop.latitude), Number(stop.longitude)]),
    ...vehicles.map((v): LatLng => [Number(v.latitude), Number(v.longitude)]),
  ]

  return (
    <div className="location-map relative h-[62vh] min-h-80 overflow-hidden">
      <MapContainer center={[TASHKENT_CENTER.lat, TASHKENT_CENTER.lng]} zoom={11} className="size-full">
        <TileLayer
          attribution='&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a>'
          url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png"
        />
        <Fit points={points} fitKey={`${selectedTripId ?? 'all'}:${stops.length}`} />
        {line.length > 1 && (
          <Polyline positions={line} pathOptions={{ color: '#3b82f6', weight: 4, opacity: 0.8 }} />
        )}
        {stops.map((stop) => (
          <CircleMarker
            key={stop.id}
            center={[Number(stop.latitude), Number(stop.longitude)]}
            radius={9}
            pathOptions={{
              color: '#ffffff',
              weight: 2,
              fillColor: STOP_COLOR[stop.status],
              fillOpacity: 0.95,
            }}
          >
            <Tooltip direction="center" permanent className="stop-number">
              {stop.sequence}
            </Tooltip>
            <Tooltip direction="top" offset={[0, -10]}>
              #{stop.order_number} {stop.customer_name} · {t(`delivery.stop_${stop.status}`)}
            </Tooltip>
          </CircleMarker>
        ))}
        {vehicles.map((vehicle) => (
          <CircleMarker
            key={vehicle.trip_id}
            center={[Number(vehicle.latitude), Number(vehicle.longitude)]}
            radius={12}
            pathOptions={{
              color: '#ffffff',
              weight: 3,
              fillColor: vehicle.online ? '#f59e0b' : '#64748b',
              fillOpacity: 1,
            }}
          >
            <Tooltip direction="top" offset={[0, -12]} permanent>
              🚚 {vehicle.vehicle_name} · {vehicle.driver_name}
            </Tooltip>
            <Tooltip direction="bottom">{formatDateTime(vehicle.recorded_at)}</Tooltip>
          </CircleMarker>
        ))}
      </MapContainer>
      <div className="pointer-events-none absolute bottom-3 left-3 z-[500] flex flex-wrap gap-3 rounded-xl bg-surface-strong px-3 py-2 text-xs shadow">
        {STATUSES.map((status) => (
          <span key={status} className="inline-flex items-center gap-1.5">
            <span className="size-2.5 rounded-full" style={{ background: STOP_COLOR[status] }} />
            {t(`delivery.stop_${status}`)}
          </span>
        ))}
      </div>
    </div>
  )
}

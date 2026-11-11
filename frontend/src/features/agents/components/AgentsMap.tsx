import 'leaflet/dist/leaflet.css'

import { useEffect } from 'react'
import { useTranslation } from 'react-i18next'
import { CircleMarker, MapContainer, Polyline, Popup, TileLayer, Tooltip, useMap } from 'react-leaflet'

import { formatDateTime } from '@/shared/utils/date'
import { TASHKENT_CENTER } from '@/shared/utils/geo'

import type { LiveLocation, RoutePoint } from '../types'

const ONLINE = '#10b981'
const OFFLINE = '#94a3b8'
const ROUTE = '#3b82f6'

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
        // No animation: two fits in a row (live → route) must both apply.
        { padding: [40, 40], maxZoom: 16, animate: false },
      )
    }
    return () => clearTimeout(timer)
    // Re-fit only when the selection changes, not on every 15 s poll.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [map, fitKey])
  return null
}

/** Live positions of all agents, or one agent's route for a day (accurate points joined by a line). */
export function AgentsMap({
  live,
  route,
  selectedId,
  onSelect,
}: {
  live: readonly LiveLocation[]
  route: readonly RoutePoint[] | null
  selectedId: string | null
  onSelect: (agentId: string) => void
}) {
  const { t } = useTranslation()
  const line: LatLng[] = (route ?? [])
    .filter((point) => point.accurate)
    .map((point) => [Number(point.latitude), Number(point.longitude)])
  const livePoints: LatLng[] = live.map((row) => [Number(row.latitude), Number(row.longitude)])
  const focus = route && line.length > 0 ? line : livePoints

  return (
    <div className="location-map relative h-[60vh] min-h-80 overflow-hidden">
      <MapContainer center={[TASHKENT_CENTER.lat, TASHKENT_CENTER.lng]} zoom={11} className="size-full">
        <TileLayer
          attribution='&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a>'
          url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png"
        />
        <Fit
          points={focus}
          fitKey={`${selectedId ?? 'all'}:${route ? route.length : 'live'}:${live.length}`}
        />
        {route && line.length > 1 && (
          <Polyline positions={line} pathOptions={{ color: ROUTE, weight: 4, opacity: 0.85 }} />
        )}
        {route?.map((point, index) => (
          <CircleMarker
            key={`${point.recorded_at}-${index}`}
            center={[Number(point.latitude), Number(point.longitude)]}
            radius={point.accurate ? 4 : 3}
            pathOptions={{
              color: '#ffffff',
              weight: 1,
              fillColor: point.accurate ? ROUTE : OFFLINE,
              fillOpacity: point.accurate ? 0.95 : 0.5,
            }}
          >
            <Tooltip>
              {formatDateTime(point.recorded_at)} · ±{point.accuracy} m
            </Tooltip>
          </CircleMarker>
        ))}
        {live.map((row) => (
          <CircleMarker
            key={row.agent_id}
            center={[Number(row.latitude), Number(row.longitude)]}
            radius={row.agent_id === selectedId ? 11 : 9}
            pathOptions={{
              color: '#ffffff',
              weight: 2,
              fillColor: row.online ? ONLINE : OFFLINE,
              fillOpacity: 0.95,
            }}
            eventHandlers={{ click: () => onSelect(row.agent_id) }}
          >
            <Tooltip direction="top" offset={[0, -8]} permanent>
              {row.name}
            </Tooltip>
            <Popup>
              <div className="flex min-w-40 flex-col gap-1 text-slate-900">
                <span className="font-semibold">{row.name}</span>
                <span>{t('agents.last_seen', { time: formatDateTime(row.recorded_at) })}</span>
                <span>±{row.accuracy} m</span>
              </div>
            </Popup>
          </CircleMarker>
        ))}
      </MapContainer>
      <div className="pointer-events-none absolute bottom-3 left-3 z-[500] flex gap-3 rounded-xl bg-surface-strong px-3 py-2 text-xs shadow">
        <span className="inline-flex items-center gap-1.5">
          <span className="size-2.5 rounded-full" style={{ background: ONLINE }} />
          {t('agents.online')}
        </span>
        <span className="inline-flex items-center gap-1.5">
          <span className="size-2.5 rounded-full" style={{ background: OFFLINE }} />
          {t('agents.offline')}
        </span>
      </div>
    </div>
  )
}

import 'leaflet/dist/leaflet.css'

import { useEffect, useMemo } from 'react'
import { useTranslation } from 'react-i18next'
import { CircleMarker, MapContainer, Popup, TileLayer, useMap } from 'react-leaflet'
import { Link } from 'react-router'

import { compareMoney, formatMoney, subtractMoney } from '@/shared/utils/money'
import { formatPhone } from '@/shared/utils/phone'
import { TASHKENT_CENTER } from '@/shared/utils/geo'

import type { CustomerPin } from '../types'

const COLORS = { debt: '#ef4444', advance: '#10b981', settled: '#3b82f6' }

function FitBounds({ pins }: { pins: readonly CustomerPin[] }) {
  const map = useMap()
  useEffect(() => {
    const timer = setTimeout(() => map.invalidateSize(), 150)
    if (pins.length > 0) {
      const lats = pins.map((pin) => Number(pin.latitude))
      const lngs = pins.map((pin) => Number(pin.longitude))
      map.fitBounds(
        [
          [Math.min(...lats), Math.min(...lngs)],
          [Math.max(...lats), Math.max(...lngs)],
        ],
        { padding: [40, 40], maxZoom: 15 },
      )
    }
    return () => clearTimeout(timer)
  }, [map, pins])
  return null
}

/** All customers with a location, coloured by balance (red = debt, green = advance, blue = settled). */
export function CustomersMap({ pins }: { pins: readonly CustomerPin[] }) {
  const { t } = useTranslation()
  const markers = useMemo(
    () =>
      pins.map((pin) => {
        const sign = compareMoney(pin.balance, '0')
        return { pin, color: sign > 0 ? COLORS.debt : sign < 0 ? COLORS.advance : COLORS.settled, sign }
      }),
    [pins],
  )

  return (
    <div className="location-map relative h-[60vh] min-h-80 overflow-hidden">
      <MapContainer center={[TASHKENT_CENTER.lat, TASHKENT_CENTER.lng]} zoom={11} className="size-full">
        <TileLayer
          attribution='&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a>'
          url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png"
        />
        <FitBounds pins={pins} />
        {markers.map(({ pin, color, sign }) => (
          <CircleMarker
            key={pin.id}
            center={[Number(pin.latitude), Number(pin.longitude)]}
            radius={8}
            pathOptions={{ color: '#ffffff', weight: 2, fillColor: color, fillOpacity: 0.95 }}
          >
            <Popup>
              <div className="flex min-w-44 flex-col gap-1 text-slate-900">
                <Link
                  to={`/shop/customers/${pin.id}`}
                  className="font-semibold text-blue-700 hover:underline"
                >
                  {pin.name}
                </Link>
                {pin.phone && <a href={`tel:${pin.phone}`}>{formatPhone(pin.phone)}</a>}
                {sign !== 0 && (
                  <span style={{ color }}>
                    {sign > 0 ? t('customers.debt') : t('customers.advance')}:{' '}
                    {formatMoney(sign > 0 ? pin.balance : subtractMoney('0', pin.balance))}
                  </span>
                )}
              </div>
            </Popup>
          </CircleMarker>
        ))}
      </MapContainer>
      <div className="pointer-events-none absolute bottom-3 left-3 z-[500] flex gap-3 rounded-xl bg-surface-strong px-3 py-2 text-xs shadow">
        {(['debt', 'advance', 'settled'] as const).map((key) => (
          <span key={key} className="inline-flex items-center gap-1.5">
            <span className="size-2.5 rounded-full" style={{ background: COLORS[key] }} />
            {t(`customers.${key}`)}
          </span>
        ))}
      </div>
    </div>
  )
}

import 'leaflet/dist/leaflet.css'

import L from 'leaflet'
import { useEffect, useMemo, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { MapContainer, Marker, TileLayer, useMap, useMapEvents } from 'react-leaflet'

import { isInUzbekistan, parseCoordinates, TASHKENT_CENTER, type LatLng } from '@/shared/utils/geo'

import { Alert } from './Alert'
import { Button } from './Button'
import { fieldClass } from './Input'
import { cn } from './cn'

/** A CSS pin (no image assets → no broken default-marker URLs in bundlers). */
const PIN = L.divIcon({
  className: '',
  html: '<span class="block size-5 -translate-x-1/2 -translate-y-full rounded-full rounded-br-none rotate-45 border-2 border-white bg-blue-600 shadow-lg"></span>',
  iconSize: [0, 0],
})

function ClickToPlace({ onPick }: { onPick: (value: LatLng) => void }) {
  useMapEvents({
    click(event) {
      onPick({ lat: event.latlng.lat.toFixed(6), lng: event.latlng.lng.toFixed(6) })
    },
  })
  return null
}

/** Keeps the map sized correctly inside modals and recentres when the value changes from outside. */
function MapSync({ center, zoom }: { center: [number, number]; zoom: number }) {
  const map = useMap()
  useEffect(() => {
    const timer = setTimeout(() => map.invalidateSize(), 150)
    return () => clearTimeout(timer)
  }, [map])
  useEffect(() => {
    map.setView(center, Math.max(map.getZoom(), zoom), { animate: true })
  }, [map, center, zoom])
  return null
}

export function LocationPicker({
  value,
  onChange,
  error,
}: {
  value: LatLng | null
  onChange: (value: LatLng | null) => void
  error?: string
}) {
  const { t } = useTranslation()
  const [link, setLink] = useState('')
  const [message, setMessage] = useState<{ tone: 'error' | 'warning' | 'success'; text: string } | null>(null)
  const [locating, setLocating] = useState(false)

  const center = useMemo<[number, number]>(
    () => (value ? [Number(value.lat), Number(value.lng)] : [TASHKENT_CENTER.lat, TASHKENT_CENTER.lng]),
    [value],
  )

  function place(next: LatLng, source: 'link' | 'gps' | 'map') {
    onChange(next)
    if (!isInUzbekistan(next)) setMessage({ tone: 'warning', text: t('location.outside_uz') })
    else if (source === 'link') setMessage({ tone: 'success', text: t('location.link_ok') })
    else setMessage(null)
  }

  function applyLink(text: string) {
    const result = parseCoordinates(text)
    if (result.ok) {
      place(result.value, 'link')
      setLink('')
    } else if (result.reason !== 'empty') {
      setMessage({
        tone: 'error',
        text: result.reason === 'short_link' ? t('location.short_link') : t('location.link_unknown'),
      })
    }
  }

  function locate() {
    if (!('geolocation' in navigator)) {
      setMessage({ tone: 'error', text: t('location.gps_unsupported') })
      return
    }
    setLocating(true)
    navigator.geolocation.getCurrentPosition(
      (position) => {
        setLocating(false)
        place({ lat: position.coords.latitude.toFixed(6), lng: position.coords.longitude.toFixed(6) }, 'gps')
        setMessage({
          tone: 'success',
          text: t('location.gps_ok', { meters: Math.round(position.coords.accuracy) }),
        })
      },
      () => {
        setLocating(false)
        setMessage({ tone: 'error', text: t('location.gps_denied') })
      },
      { enableHighAccuracy: true, timeout: 15_000, maximumAge: 0 },
    )
  }

  return (
    <div className="flex flex-col gap-3">
      <div className="flex flex-col gap-1.5">
        <label htmlFor="location-link" className="text-xs font-medium text-muted">
          {t('location.paste_label')}
        </label>
        <div className="flex gap-2">
          <input
            id="location-link"
            className={cn(fieldClass, 'min-w-0 flex-1 border-line')}
            placeholder={t('location.paste_placeholder')}
            value={link}
            onChange={(event) => setLink(event.target.value)}
            onPaste={(event) => {
              const pasted = event.clipboardData.getData('text')
              if (pasted) {
                event.preventDefault()
                setLink(pasted)
                applyLink(pasted)
              }
            }}
            onKeyDown={(event) => {
              if (event.key === 'Enter') {
                event.preventDefault()
                applyLink(link)
              }
            }}
          />
          <Button variant="secondary" onClick={() => applyLink(link)} disabled={!link.trim()}>
            {t('location.apply')}
          </Button>
        </div>
        <p className="text-xs text-faint">{t('location.paste_hint')}</p>
      </div>

      <div
        className={cn(
          'location-map relative h-64 overflow-hidden rounded-xl border',
          error ? 'border-red-500' : 'border-line',
        )}
      >
        <MapContainer
          center={center}
          zoom={value ? 16 : 12}
          scrollWheelZoom
          className="size-full"
          attributionControl
        >
          <TileLayer
            attribution='&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a>'
            url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png"
          />
          <MapSync center={center} zoom={value ? 15 : 12} />
          <ClickToPlace onPick={(next) => place(next, 'map')} />
          {value && (
            <Marker
              position={[Number(value.lat), Number(value.lng)]}
              icon={PIN}
              draggable
              eventHandlers={{
                dragend(event) {
                  const { lat, lng } = (event.target as L.Marker).getLatLng()
                  place({ lat: lat.toFixed(6), lng: lng.toFixed(6) }, 'map')
                },
              }}
            />
          )}
        </MapContainer>
        {!value && (
          <p className="pointer-events-none absolute inset-x-0 top-3 z-[500] mx-auto w-fit rounded-full bg-surface-strong px-3 py-1 text-xs text-muted shadow">
            {t('location.click_hint')}
          </p>
        )}
      </div>

      <div className="flex flex-wrap items-center gap-2">
        <Button variant="secondary" size="sm" onClick={locate} loading={locating}>
          {t('location.my_location')}
        </Button>
        {value && (
          <>
            <span className="font-mono text-xs text-muted" data-testid="location-value">
              {value.lat}, {value.lng}
            </span>
            <Button
              variant="ghost"
              size="sm"
              onClick={() => {
                onChange(null)
                setMessage(null)
              }}
            >
              {t('location.clear')}
            </Button>
          </>
        )}
      </div>

      {message && <Alert tone={message.tone}>{message.text}</Alert>}
      {error && <p className="text-xs text-red-500 dark:text-red-400">{error}</p>}
    </div>
  )
}

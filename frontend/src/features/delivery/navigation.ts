import type { StopStatus } from './types'

/** Stop pin colours by status (map and driver list). */
export const STOP_COLOR: Record<StopStatus, string> = {
  pending: '#94a3b8',
  arrived: '#3b82f6',
  delivered: '#10b981',
  failed: '#ef4444',
  skipped: '#64748b',
}

/** Deep links that open a location in a navigation app (no in-app turn-by-turn). */
export function navigationLinks(
  latitude: string,
  longitude: string,
): Array<{ key: 'yandex_nav' | 'yandex_maps' | 'google'; href: string }> {
  const lat = Number(latitude).toFixed(6)
  const lng = Number(longitude).toFixed(6)
  return [
    { key: 'yandex_nav', href: `yandexnavi://build_route_on_map?lat_to=${lat}&lon_to=${lng}` },
    { key: 'yandex_maps', href: `https://yandex.uz/maps/?rtext=~${lat},${lng}&rtt=auto` },
    {
      key: 'google',
      href: `https://www.google.com/maps/dir/?api=1&destination=${lat},${lng}&travelmode=driving`,
    },
  ]
}

/** kg with up to 1 decimal: "22.500" → "22,5 kg". */
export function formatKg(value: string | null | undefined): string {
  if (value === null || value === undefined) return '—'
  const number = Math.round(Number(value) * 10) / 10
  return `${String(number).replace('.', ',')} kg`
}

/** Planned load vs capacity, 0–100+ (null without a capacity). */
export function loadPercent(plannedKg: string, capacityKg: string | null): number | null {
  if (!capacityKg || Number(capacityKg) <= 0) return null
  return Math.round((Number(plannedKg) * 100) / Number(capacityKg))
}

/** Couriers use the same trip pages: drivers in their app, agents and the shop admin under /shop. */
export function courierBase(pathname: string): { list: string; trip: (id: string) => string } {
  return pathname.startsWith('/shop')
    ? { list: '/shop/my-trips', trip: (id) => `/shop/my-trips/${id}` }
    : { list: '/driver', trip: (id) => `/driver/trips/${id}` }
}

/** "Damas · 01 A 123 BC", or the "own transport" label when the trip has no vehicle. */
export function vehicleLabel(vehicle: { name: string; plate_display: string } | null, own: string): string {
  return vehicle ? `${vehicle.name} · ${vehicle.plate_display}` : own
}

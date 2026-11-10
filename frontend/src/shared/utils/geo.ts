/**
 * Extract coordinates from what people actually paste: "41.31, 69.24", Google Maps / Yandex Maps /
 * OpenStreetMap / 2GIS links, or a "geo:" URI. Returns 6-decimal strings for the API, or null.
 */

export interface LatLng {
  lat: string
  lng: string
}

export type ParseResult =
  { ok: true; value: LatLng } | { ok: false; reason: 'empty' | 'short_link' | 'unknown' }

const NUM = String.raw`(-?\d{1,3}(?:\.\d+)?)`

function make(lat: number, lng: number): LatLng | null {
  if (!Number.isFinite(lat) || !Number.isFinite(lng)) return null
  if (Math.abs(lat) > 90 || Math.abs(lng) > 180) return null
  return { lat: lat.toFixed(6), lng: lng.toFixed(6) }
}

function pair(match: RegExpMatchArray | null, order: 'latlng' | 'lnglat' = 'latlng'): LatLng | null {
  if (!match?.[1] || !match[2]) return null
  const a = Number(match[1])
  const b = Number(match[2])
  return order === 'latlng' ? make(a, b) : make(b, a)
}

export function parseCoordinates(input: string): ParseResult {
  const text = input.trim()
  if (!text) return { ok: false, reason: 'empty' }

  // Short links (maps.app.goo.gl, goo.gl/maps, yandex …/-/…) only redirect; they carry no coordinates.
  if (/(maps\.app\.goo\.gl|goo\.gl\/maps|yandex\.[a-z.]+\/maps\/-\/)/i.test(text)) {
    return { ok: false, reason: 'short_link' }
  }

  let decoded = text
  try {
    decoded = decodeURIComponent(text)
  } catch {
    // keep raw text
  }

  const candidates: Array<LatLng | null> = [
    // Google: ...!3d41.31!4d69.24 (exact pin) — preferred over the viewport "@"
    pair(decoded.match(new RegExp(String.raw`!3d${NUM}!4d${NUM}`))),
    // Google: /@41.31,69.24,17z
    pair(decoded.match(new RegExp(String.raw`@${NUM},${NUM}`))),
    // Google: ?q=41.31,69.24 / query= / ll= (Google order lat,lng)
    pair(decoded.match(new RegExp(String.raw`[?&](?:q|query|destination|center)=${NUM},\s*${NUM}`))),
    // Yandex: pt=lng,lat or ll=lng,lat (Yandex order lng,lat)
    pair(decoded.match(new RegExp(String.raw`[?&]pt=${NUM},${NUM}`)), 'lnglat'),
    /yandex\./i.test(decoded)
      ? pair(decoded.match(new RegExp(String.raw`[?&]ll=${NUM},${NUM}`)), 'lnglat')
      : null,
    // OpenStreetMap: mlat=..&mlon=.. or #map=17/41.31/69.24
    pair(decoded.match(new RegExp(String.raw`mlat=${NUM}&mlon=${NUM}`))),
    pair(decoded.match(new RegExp(String.raw`#map=\d+/${NUM}/${NUM}`))),
    // 2GIS: /geo/69.24,41.31 or m=69.24,41.31 (lng,lat)
    pair(decoded.match(new RegExp(String.raw`2gis\.[a-z]+/.*?(?:geo/|[?&]m=)${NUM},${NUM}`)), 'lnglat'),
    // geo:41.31,69.24
    pair(decoded.match(new RegExp(String.raw`^geo:${NUM},${NUM}`))),
    // plain "41.311081, 69.240562" or "41.311081 69.240562"
    pair(decoded.match(new RegExp(String.raw`^${NUM}\s*[,;\s]\s*${NUM}$`))),
  ]

  const found = candidates.find((value) => value !== null)
  return found ? { ok: true, value: found } : { ok: false, reason: 'unknown' }
}

/** Rough bounding box of Uzbekistan, used only to warn about an obviously wrong point. */
export function isInUzbekistan({ lat, lng }: LatLng): boolean {
  const a = Number(lat)
  const b = Number(lng)
  return a >= 37 && a <= 45.7 && b >= 55.9 && b <= 73.2
}

export const TASHKENT_CENTER = { lat: 41.311081, lng: 69.240562 }

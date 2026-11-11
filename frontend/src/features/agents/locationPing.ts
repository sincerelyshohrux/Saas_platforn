import { useEffect } from 'react'
import { create } from 'zustand'

import { sendLocation } from './api'

export type GeoStatus = 'idle' | 'ok' | 'denied' | 'unsupported' | 'error'

interface GeoState {
  status: GeoStatus
  lastSentAt: string | null
  set: (patch: Partial<Pick<GeoState, 'status' | 'lastSentAt'>>) => void
}

/** Shown on the agent's home page so they know whether their position is being shared. */
export const useGeoStatus = create<GeoState>((set) => ({
  status: 'idle',
  lastSentAt: null,
  set: (patch) => set(patch),
}))

const INTERVAL_MS = 60_000

/**
 * Sends the agent's position every 60 s while the app is open AND visible.
 * A web page cannot track in the background or with the screen locked (needs a native app).
 */
export function useLocationPing(enabled: boolean): void {
  useEffect(() => {
    if (!enabled) return
    const { set } = useGeoStatus.getState()
    if (!('geolocation' in navigator)) {
      set({ status: 'unsupported' })
      return
    }
    let stopped = false

    function ping() {
      if (stopped || document.visibilityState !== 'visible') return
      navigator.geolocation.getCurrentPosition(
        (position) => {
          if (stopped) return
          sendLocation({
            latitude: position.coords.latitude.toFixed(6),
            longitude: position.coords.longitude.toFixed(6),
            accuracy: Math.round(position.coords.accuracy),
          })
            .then(() => set({ status: 'ok', lastSentAt: new Date().toISOString() }))
            .catch(() => set({ status: 'error' }))
        },
        (error) => set({ status: error.code === error.PERMISSION_DENIED ? 'denied' : 'error' }),
        { enableHighAccuracy: true, timeout: 20_000, maximumAge: 30_000 },
      )
    }

    ping()
    const timer = setInterval(ping, INTERVAL_MS)
    document.addEventListener('visibilitychange', ping)
    return () => {
      stopped = true
      clearInterval(timer)
      document.removeEventListener('visibilitychange', ping)
    }
  }, [enabled])
}

import { useQueryClient } from '@tanstack/react-query'
import { useEffect } from 'react'

import { useAuthStore } from '@/features/auth/store'
import { orderKeys } from '@/features/orders/hooks'
import type { OrderSource } from '@/features/orders/types'
import { api, refreshAccessToken } from '@/shared/api/client'

import { useRealtimeStore, type OrderEvent } from './store'

const CLOSE_UNAUTHORIZED = 4401
const CLOSE_FORBIDDEN = 4403
const PING_MS = 25_000
const POLL_MS = 15_000
const MAX_BACKOFF_MS = 30_000

interface LiveOrder {
  id: string
  number: number
  customer: { name: string }
  created_by: { name: string }
  source: OrderSource
  total: string
  created_at: string
}

function socketUrl(): string {
  const configured = import.meta.env.VITE_WS_URL as string | undefined
  if (configured) return `${configured.replace(/\/$/, '')}/ws/shop/`
  const scheme = window.location.protocol === 'https:' ? 'wss' : 'ws'
  return `${scheme}://${window.location.host}/ws/shop/`
}

/** Short beep through WebAudio (no asset needed); silently skipped when audio is blocked. */
function beep(): void {
  try {
    const context = new AudioContext()
    const oscillator = context.createOscillator()
    const gain = context.createGain()
    oscillator.frequency.value = 880
    gain.gain.setValueAtTime(0.08, context.currentTime)
    gain.gain.exponentialRampToValueAtTime(0.0001, context.currentTime + 0.35)
    oscillator.connect(gain).connect(context.destination)
    oscillator.start()
    oscillator.stop(context.currentTime + 0.35)
    oscillator.onended = () => void context.close()
  } catch {
    // Autoplay policy or no audio device.
  }
}

/**
 * Shop admin live feed: WebSocket `/ws/shop/` with the access token as the first message.
 * While the socket is down, `/orders/live/?since=` is polled every 15 s, so no order is missed.
 */
export function useShopEvents(enabled: boolean): void {
  const queryClient = useQueryClient()

  useEffect(() => {
    if (!enabled) return
    let socket: WebSocket | null = null
    let stopped = false
    let attempt = 0
    let since = new Date().toISOString()
    let reconnectTimer: ReturnType<typeof setTimeout> | undefined
    let pingTimer: ReturnType<typeof setInterval> | undefined
    let pollTimer: ReturnType<typeof setInterval> | undefined

    function receive(events: OrderEvent[]) {
      let fresh = false
      for (const event of events) {
        if (event.created_at > since) since = event.created_at
        if (useRealtimeStore.getState().push(event)) fresh = true
      }
      if (!fresh) return
      beep()
      void queryClient.invalidateQueries({ queryKey: orderKeys.all })
      void queryClient.invalidateQueries({ queryKey: ['analytics'] })
    }

    async function poll() {
      try {
        const { data } = await api.get<LiveOrder[]>('/orders/live/', { params: { since } })
        receive(
          data.map((order) => ({
            id: order.id,
            number: order.number,
            customer_name: order.customer.name,
            created_by_name: order.created_by.name,
            source: order.source,
            total: order.total,
            created_at: order.created_at,
          })),
        )
      } catch {
        // Next tick retries.
      }
    }

    function startPolling() {
      pollTimer ??= setInterval(() => void poll(), POLL_MS)
    }

    function stopPolling() {
      clearInterval(pollTimer)
      pollTimer = undefined
    }

    function scheduleReconnect() {
      if (stopped) return
      startPolling()
      const delay = Math.min(MAX_BACKOFF_MS, 1000 * 2 ** attempt) + Math.random() * 500
      attempt += 1
      reconnectTimer = setTimeout(connect, delay)
    }

    function connect() {
      const token = useAuthStore.getState().accessToken
      if (stopped || !token) return scheduleReconnect()
      socket = new WebSocket(socketUrl())
      socket.onopen = () => socket?.send(JSON.stringify({ type: 'auth', token }))
      socket.onmessage = (message) => {
        let data: { type?: string; order?: OrderEvent }
        try {
          data = JSON.parse(String(message.data)) as typeof data
        } catch {
          return
        }
        if (data.type === 'ready') {
          attempt = 0
          stopPolling()
          // Catch up on anything created while the socket was down.
          void poll()
          pingTimer = setInterval(() => socket?.send(JSON.stringify({ type: 'ping' })), PING_MS)
        } else if (data.type === 'order.new' && data.order) {
          receive([data.order])
        }
      }
      socket.onclose = (event) => {
        clearInterval(pingTimer)
        socket = null
        if (stopped) return
        if (event.code === CLOSE_FORBIDDEN) {
          startPolling()
          return
        }
        if (event.code === CLOSE_UNAUTHORIZED) {
          void refreshAccessToken()
            .catch(() => undefined)
            .finally(scheduleReconnect)
          return
        }
        scheduleReconnect()
      }
    }

    connect()
    return () => {
      stopped = true
      clearTimeout(reconnectTimer)
      clearInterval(pingTimer)
      stopPolling()
      socket?.close()
    }
  }, [enabled, queryClient])
}

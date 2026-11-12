import { create } from 'zustand'

import type { OrderSource } from '@/features/orders/types'
import type { IsoDateTime, Money, Uuid } from '@/shared/api/types'

/** One new-order event, from the WebSocket or the polling fallback. */
export interface OrderEvent {
  id: Uuid
  number: number
  customer_name: string
  total: Money
  source: OrderSource
  created_by_name: string
  created_at: IsoDateTime
}

const MAX_TOASTS = 4

interface RealtimeState {
  toasts: OrderEvent[]
  /** New orders since the admin last opened the orders page (nav badge). */
  unseen: number
  /** Ids already shown, so the WebSocket and the polling catch-up never double-count. */
  seen: Set<Uuid>
  push: (event: OrderEvent) => boolean
  dismiss: (id: Uuid) => void
  markSeen: () => void
}

export const useRealtimeStore = create<RealtimeState>()((set, get) => ({
  toasts: [],
  unseen: 0,
  seen: new Set(),
  push: (event) => {
    if (get().seen.has(event.id)) return false
    set((state) => ({
      seen: new Set(state.seen).add(event.id),
      toasts: [event, ...state.toasts].slice(0, MAX_TOASTS),
      unseen: state.unseen + 1,
    }))
    return true
  },
  dismiss: (id) => set((state) => ({ toasts: state.toasts.filter((toast) => toast.id !== id) })),
  markSeen: () => set({ unseen: 0 }),
}))

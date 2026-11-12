import { create } from 'zustand'

import type { Uuid } from '@/shared/api/types'

import type { TmaProduct } from './api'
import { shopSlug } from './telegram'

export interface CartItem {
  product: TmaProduct
  quantity: string
}

const storageKey = () => `tma:cart:${shopSlug()}`

function load(): Record<Uuid, CartItem> {
  try {
    const raw = localStorage.getItem(storageKey())
    const parsed: unknown = raw ? JSON.parse(raw) : {}
    return parsed && typeof parsed === 'object' ? (parsed as Record<Uuid, CartItem>) : {}
  } catch {
    return {}
  }
}

function save(items: Record<Uuid, CartItem>): void {
  try {
    localStorage.setItem(storageKey(), JSON.stringify(items))
  } catch {
    // Storage full or blocked: the cart still works for this visit.
  }
}

interface CartState {
  items: Record<Uuid, CartItem>
  set: (product: TmaProduct, quantity: string | null) => void
  clear: () => void
}

/** The cart survives closing the Mini App (per shop, on this device). */
export const useCart = create<CartState>()((set) => ({
  items: load(),
  set: (product, quantity) =>
    set((state) => {
      const items = { ...state.items }
      if (quantity === null) delete items[product.id]
      else items[product.id] = { product, quantity }
      save(items)
      return { items }
    }),
  clear: () => {
    save({})
    set({ items: {} })
  },
}))

/** Step by 1 for every unit; fractional units can also be typed. */
export function stepQuantity(current: string | undefined, delta: 1 | -1): string | null {
  const value = Math.round((Number(current ?? '0') + delta) * 1000) / 1000
  return value > 0 ? String(value) : null
}

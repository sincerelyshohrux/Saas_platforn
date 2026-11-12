import { create } from 'zustand'

import type { Uuid } from '@/shared/api/types'

export type Tab = 'catalog' | 'cart' | 'orders' | 'me'
export type Screen =
  { name: 'tab' } | { name: 'checkout' } | { name: 'order'; id: Uuid; justPlaced?: boolean }

interface NavState {
  tab: Tab
  screen: Screen
  comment: string
  go: (tab: Tab) => void
  open: (screen: Screen) => void
  back: () => void
  setComment: (comment: string) => void
}

/** Tiny in-app navigation: four tabs plus two pushed screens (checkout, order detail). */
export const useNav = create<NavState>()((set) => ({
  tab: 'catalog',
  screen: { name: 'tab' },
  comment: '',
  go: (tab) => set({ tab, screen: { name: 'tab' } }),
  open: (screen) => set({ screen }),
  back: () =>
    set((state) =>
      state.screen.name === 'checkout'
        ? { screen: { name: 'tab' }, tab: 'cart' }
        : { screen: { name: 'tab' } },
    ),
  setComment: (comment) => set({ comment }),
}))

import { useEffect, useRef } from 'react'

import { webApp } from './telegram'

/** Telegram's native back arrow in the header while a pushed screen is open. */
export function useBackButton(onBack: (() => void) | null): void {
  const handler = useRef(onBack)
  useEffect(() => {
    handler.current = onBack
  }, [onBack])
  const active = onBack !== null
  useEffect(() => {
    const app = webApp()
    if (!app || !active) return
    const listener = () => handler.current?.()
    app.BackButton.onClick(listener)
    app.BackButton.show()
    return () => {
      app.BackButton.offClick(listener)
      app.BackButton.hide()
    }
  }, [active])
}

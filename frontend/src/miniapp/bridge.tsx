import { useEffect, useRef } from 'react'

import { Button } from '@/shared/ui/Button'

import { webApp } from './telegram'

/**
 * Primary action at the bottom of the screen: Telegram's native MainButton inside Telegram,
 * a sticky regular button in a normal browser (dev / QA).
 */
export function BottomAction({
  text,
  onClick,
  disabled = false,
  loading = false,
}: {
  text: string
  onClick: () => void
  disabled?: boolean
  loading?: boolean
}) {
  const app = webApp()
  const handler = useRef(onClick)
  useEffect(() => {
    handler.current = onClick
  }, [onClick])

  useEffect(() => {
    if (!app) return
    const button = app.MainButton
    const listener = () => handler.current()
    button.onClick(listener)
    return () => {
      button.offClick(listener)
      button.hideProgress()
      button.hide()
    }
  }, [app])

  useEffect(() => {
    if (!app) return
    const button = app.MainButton
    button.setText(text).show()
    if (disabled) button.disable()
    else button.enable()
    if (loading) button.showProgress(false)
    else button.hideProgress()
  }, [app, text, disabled, loading])

  if (app) return null
  return (
    <div className="sticky bottom-16 z-10 -mx-4 bg-gradient-to-t from-app via-app/95 to-transparent px-4 pt-4 pb-2">
      <Button className="w-full" disabled={disabled} loading={loading} onClick={onClick}>
        {text}
      </Button>
    </div>
  )
}

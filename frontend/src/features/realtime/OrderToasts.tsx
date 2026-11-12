import { useEffect } from 'react'
import { useTranslation } from 'react-i18next'
import { Link } from 'react-router'

import { IconClose } from '@/shared/ui/icons'
import { formatMoney } from '@/shared/utils/money'

import { useRealtimeStore, type OrderEvent } from './store'

const TOAST_MS = 8000

function Toast({ event }: { event: OrderEvent }) {
  const { t } = useTranslation()
  const dismiss = useRealtimeStore((state) => state.dismiss)

  useEffect(() => {
    const timer = setTimeout(() => dismiss(event.id), TOAST_MS)
    return () => clearTimeout(timer)
  }, [dismiss, event.id])

  return (
    <div
      role="status"
      className="card pointer-events-auto flex w-80 max-w-[calc(100vw-2rem)] items-start gap-3 p-3 text-sm shadow-lg"
    >
      <span className="mt-1 size-2.5 shrink-0 rounded-full bg-emerald-500" aria-hidden />
      <Link
        to={`/shop/orders?order=${event.id}`}
        className="min-w-0 flex-1"
        onClick={() => dismiss(event.id)}
      >
        <p className="font-semibold">{t('realtime.new_order', { number: event.number })}</p>
        <p className="truncate text-muted">
          {event.customer_name} · {formatMoney(event.total, { currency: true })}
        </p>
        <p className="truncate text-xs text-faint">
          {t(`orders.source_${event.source}`)} · {event.created_by_name}
        </p>
      </Link>
      <button
        type="button"
        className="text-faint hover:text-fg"
        aria-label={t('common.close')}
        onClick={() => dismiss(event.id)}
      >
        <IconClose size={16} />
      </button>
    </div>
  )
}

/** Bottom-right stack of "new order" notifications for the shop admin. */
export function OrderToasts() {
  const toasts = useRealtimeStore((state) => state.toasts)
  if (toasts.length === 0) return null
  return (
    <div
      className="pointer-events-none fixed right-4 bottom-4 z-[70] flex flex-col gap-2"
      data-testid="order-toasts"
    >
      {toasts.map((event) => (
        <Toast key={event.id} event={event} />
      ))}
    </div>
  )
}

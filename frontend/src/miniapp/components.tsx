import { useState } from 'react'
import { useTranslation } from 'react-i18next'

import { Badge } from '@/shared/ui/Badge'
import { formatQuantity, isFractionalUnit, parseQuantityInput } from '@/shared/utils/quantity'

import type { TmaOrderStatus, TmaProduct } from './api'
import { stepQuantity, useCart } from './cart'
import { haptic } from './telegram'

const STATUS_TONE = {
  new: 'info',
  confirmed: 'warning',
  in_delivery: 'warning',
  delivered: 'success',
  cancelled: 'danger',
} as const

export function OrderStatusBadge({ status }: { status: TmaOrderStatus }) {
  const { t } = useTranslation()
  return (
    <Badge tone={STATUS_TONE[status]} dot>
      {t(`orders.status_${status}`)}
    </Badge>
  )
}

/** Add-to-cart button that turns into −/quantity/+ once the product is in the cart. */
export function Stepper({ product }: { product: TmaProduct }) {
  const { t } = useTranslation()
  const quantity = useCart((state) => state.items[product.id]?.quantity)
  const setQuantity = useCart((state) => state.set)
  const [editing, setEditing] = useState<string | null>(null)

  function change(next: string | null) {
    haptic('light')
    setQuantity(product, next)
  }

  if (!quantity) {
    return (
      <button
        type="button"
        disabled={!product.in_stock}
        className="h-9 rounded-lg bg-brand-500 text-sm font-semibold text-white disabled:bg-subtle disabled:text-faint"
        onClick={() => change('1')}
      >
        {t('tma.add')}
      </button>
    )
  }

  return (
    <div className="flex h-9 items-center justify-between rounded-lg bg-brand-500/10 text-brand-600 dark:text-brand-300">
      <button
        type="button"
        className="h-full w-9 text-lg font-semibold"
        aria-label={t('tma.less')}
        onClick={() => change(stepQuantity(quantity, -1))}
      >
        −
      </button>
      {isFractionalUnit(product.unit) && editing !== null ? (
        <input
          autoFocus
          inputMode="decimal"
          className="w-16 bg-transparent text-center text-sm font-semibold outline-none"
          value={editing}
          onChange={(event) => setEditing(event.target.value)}
          onBlur={() => {
            const parsed = parseQuantityInput(editing, product.unit)
            if (parsed) change(parsed)
            setEditing(null)
          }}
        />
      ) : (
        <button
          type="button"
          className="min-w-0 truncate text-sm font-semibold tabular-nums"
          onClick={() => isFractionalUnit(product.unit) && setEditing(quantity.replace('.', ','))}
        >
          {formatQuantity(quantity, product.unit)}
        </button>
      )}
      <button
        type="button"
        className="h-full w-9 text-lg font-semibold"
        aria-label={t('tma.more_qty')}
        onClick={() => change(stepQuantity(quantity, 1))}
      >
        +
      </button>
    </div>
  )
}

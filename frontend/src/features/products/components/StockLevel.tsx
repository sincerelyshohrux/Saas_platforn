import { useTranslation } from 'react-i18next'

import { cn } from '@/shared/ui/cn'
import { formatQuantity } from '@/shared/utils/quantity'

import type { Product } from '../types'

/**
 * Stock with a level bar relative to the reorder point (min_stock).
 * Quantities are display-only here, so Number() is acceptable (never used for money).
 */
export function StockLevel({ product }: { product: Product }) {
  const { t } = useTranslation()
  const stock = Number(product.stock)
  const min = Number(product.min_stock)
  const empty = stock <= 0
  const tone = empty ? 'bg-red-500' : product.is_low_stock ? 'bg-amber-500' : 'bg-emerald-500'
  const ratio = min > 0 ? Math.min(1, stock / (min * 3)) : empty ? 0 : 1

  return (
    <div className="flex min-w-36 flex-col gap-1">
      <div className="flex items-baseline justify-between gap-2">
        <span className={cn('font-semibold tabular-nums', empty && 'text-red-600 dark:text-red-400')}>
          {formatQuantity(product.stock, product.unit)}
        </span>
        {min > 0 && (
          <span className="text-xs text-muted">
            {t('products.min_short', { value: formatQuantity(product.min_stock) })}
          </span>
        )}
      </div>
      <div className="h-1.5 overflow-hidden rounded-full bg-subtle" aria-hidden="true">
        <div className={cn('h-full rounded-full', tone)} style={{ width: `${Math.round(ratio * 100)}%` }} />
      </div>
    </div>
  )
}

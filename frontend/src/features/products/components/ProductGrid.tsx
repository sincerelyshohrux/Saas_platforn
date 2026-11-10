import { useTranslation } from 'react-i18next'

import { Badge } from '@/shared/ui/Badge'
import { Button } from '@/shared/ui/Button'
import { cn } from '@/shared/ui/cn'
import { Skeleton } from '@/shared/ui/Skeleton'
import { formatMoney } from '@/shared/utils/money'
import { formatQuantity } from '@/shared/utils/quantity'

import type { Product } from '../types'
import type { ProductAction } from './ProductsTable'

/** Stable soft gradient per product code, for cards without a photo. */
const PALETTES = [
  'from-sky-500/25 to-indigo-500/10',
  'from-teal-500/25 to-cyan-500/10',
  'from-amber-500/25 to-orange-500/10',
  'from-violet-500/25 to-fuchsia-500/10',
  'from-emerald-500/25 to-lime-500/10',
  'from-rose-500/25 to-pink-500/10',
]

function palette(code: string): string {
  let hash = 0
  for (const char of code) hash = (hash * 31 + char.charCodeAt(0)) >>> 0
  return PALETTES[hash % PALETTES.length]!
}

function StockChip({ product }: { product: Product }) {
  const { t } = useTranslation()
  const empty = Number(product.stock) <= 0
  const tone = !product.is_active
    ? 'neutral'
    : empty
      ? 'danger'
      : product.is_low_stock
        ? 'warning'
        : 'success'
  return (
    <Badge tone={tone} dot>
      {!product.is_active
        ? t('products.inactive')
        : empty
          ? t('products.out_of_stock')
          : t('products.in_stock_amount', { value: formatQuantity(product.stock, product.unit) })}
    </Badge>
  )
}

export function ProductGrid({
  products,
  loading,
  canEdit,
  onAction,
}: {
  products: readonly Product[]
  loading: boolean
  canEdit: boolean
  onAction: (action: ProductAction, product: Product) => void
}) {
  const { t } = useTranslation()

  if (loading) {
    return (
      <div className="grid grid-cols-2 gap-4 p-4 sm:grid-cols-3 lg:grid-cols-4 xl:grid-cols-5">
        {Array.from({ length: 10 }, (_, index) => (
          <Skeleton key={index} className="aspect-[4/5] rounded-2xl" />
        ))}
      </div>
    )
  }

  return (
    <ul className="grid grid-cols-2 gap-4 p-4 sm:grid-cols-3 lg:grid-cols-4 xl:grid-cols-5">
      {products.map((product) => (
        <li
          key={product.id}
          className={cn(
            'group flex flex-col overflow-hidden rounded-2xl border border-line bg-subtle transition hover:-translate-y-0.5 hover:border-line-strong',
            !product.is_active && 'opacity-60',
          )}
        >
          <div
            className={cn(
              'relative flex aspect-square items-center justify-center bg-gradient-to-br',
              palette(product.code),
            )}
          >
            {product.image_url ? (
              <img src={product.image_url} alt="" loading="lazy" className="size-full object-cover" />
            ) : (
              <span className="text-3xl font-semibold tracking-tight text-fg/70">
                {product.name.slice(0, 2).toUpperCase()}
              </span>
            )}
            {canEdit && (
              <div className="absolute inset-x-2 bottom-2 flex gap-1 opacity-0 transition group-focus-within:opacity-100 group-hover:opacity-100">
                <Button
                  size="sm"
                  className="flex-1"
                  onClick={() => onAction('add', product)}
                  disabled={!product.is_active}
                  aria-label={t('products.add_stock_for', { name: product.name })}
                >
                  + {t('products.receive')}
                </Button>
                <Button size="sm" variant="secondary" onClick={() => onAction('edit', product)}>
                  {t('products.edit')}
                </Button>
              </div>
            )}
          </div>
          <div className="flex flex-1 flex-col gap-1 p-3">
            <p className="line-clamp-2 text-sm font-medium" title={product.name}>
              {product.name}
            </p>
            <p className="font-mono text-xs text-faint">{product.code}</p>
            <div className="mt-auto flex flex-wrap items-center justify-between gap-2 pt-2">
              <span className="text-sm font-semibold tabular-nums">{formatMoney(product.price)}</span>
              <StockChip product={product} />
            </div>
          </div>
        </li>
      ))}
    </ul>
  )
}

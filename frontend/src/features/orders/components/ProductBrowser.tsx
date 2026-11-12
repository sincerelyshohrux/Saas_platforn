import { useState } from 'react'
import { useTranslation } from 'react-i18next'

import { useCategories, useProducts } from '@/features/products/hooks'
import type { Product } from '@/features/products/types'
import { cn } from '@/shared/ui/cn'
import { IconBox } from '@/shared/ui/icons'
import { Pagination } from '@/shared/ui/Pagination'
import { Skeleton } from '@/shared/ui/Skeleton'
import { formatMoney } from '@/shared/utils/money'
import { formatQuantity, isPositiveQuantity } from '@/shared/utils/quantity'

const PAGE_SIZE = 24

/**
 * Tap-to-add catalog under the order form: category chips + product tiles, for people who do not
 * remember codes. Each tap adds one unit (or +1 if already in the cart).
 */
export function ProductBrowser({
  inCart,
  onAdd,
}: {
  /** productId → quantity text currently in the cart. */
  inCart: ReadonlyMap<string, string>
  onAdd: (product: Product) => void
}) {
  const { t } = useTranslation()
  const [category, setCategory] = useState<string | undefined>()
  const [page, setPage] = useState(1)
  const categories = useCategories()
  const products = useProducts({
    page,
    page_size: PAGE_SIZE,
    is_active: 'true',
    category,
    ordering: 'name',
  })

  const chips = [
    { id: undefined as string | undefined, name: t('orders.browse_all') },
    ...(categories.data ?? []).map((item) => ({ id: item.id as string | undefined, name: item.name })),
  ]

  return (
    <section className="card flex flex-col gap-3 p-4 sm:p-5" data-testid="product-browser">
      <div>
        <h2 className="text-sm font-semibold">{t('orders.browse_title')}</h2>
        <p className="text-xs text-faint">{t('orders.browse_hint')}</p>
      </div>
      {chips.length > 1 && (
        <div className="-mx-1 flex gap-2 overflow-x-auto px-1 pb-1">
          {chips.map((chip) => (
            <button
              key={chip.id ?? 'all'}
              type="button"
              onClick={() => {
                setCategory(chip.id)
                setPage(1)
              }}
              className={cn(
                'h-8 shrink-0 rounded-full border px-3 text-xs font-medium whitespace-nowrap transition-colors',
                category === chip.id
                  ? 'border-brand-500 bg-brand-500 text-white'
                  : 'border-line bg-field text-muted hover:text-fg',
              )}
            >
              {chip.name}
            </button>
          ))}
        </div>
      )}
      {products.isPending ? (
        <div className="grid grid-cols-2 gap-2 sm:grid-cols-3 lg:grid-cols-4">
          {Array.from({ length: 8 }, (_, index) => (
            <Skeleton key={index} className="h-20" />
          ))}
        </div>
      ) : (products.data?.results.length ?? 0) === 0 ? (
        <p className="py-6 text-center text-sm text-faint">{t('orders.browse_empty')}</p>
      ) : (
        <div className="grid grid-cols-2 gap-2 sm:grid-cols-3 lg:grid-cols-4">
          {products.data?.results.map((product) => {
            const quantity = inCart.get(product.id)
            const out = !isPositiveQuantity(product.stock)
            return (
              <button
                key={product.id}
                type="button"
                onClick={() => onAdd(product)}
                className={cn(
                  'relative flex items-center gap-2 rounded-xl border p-2 text-left transition-colors',
                  quantity
                    ? 'border-brand-500 bg-brand-500/10'
                    : 'border-line bg-field hover:border-line-strong hover:bg-subtle',
                )}
              >
                <span className="flex size-11 shrink-0 items-center justify-center overflow-hidden rounded-lg bg-subtle text-faint">
                  {product.thumbnail_url ? (
                    <img
                      src={product.thumbnail_url}
                      alt=""
                      loading="lazy"
                      className="size-full object-cover"
                    />
                  ) : (
                    <IconBox size={18} />
                  )}
                </span>
                <span className="min-w-0 flex-1">
                  <span className="line-clamp-2 text-xs leading-snug font-medium">{product.name}</span>
                  <span className="block text-xs text-faint tabular-nums">
                    {formatMoney(product.price)}
                    {' · '}
                    <span className={cn(out && 'text-red-600 dark:text-red-400')}>
                      {formatQuantity(product.stock, product.unit)}
                    </span>
                  </span>
                </span>
                {quantity && (
                  <span className="absolute -top-1.5 -right-1.5 min-w-5 rounded-full bg-brand-500 px-1.5 text-center text-[11px] leading-5 font-semibold text-white">
                    {quantity}
                  </span>
                )}
              </button>
            )
          })}
        </div>
      )}
      {products.data && products.data.count > PAGE_SIZE && (
        <Pagination page={page} pageSize={PAGE_SIZE} count={products.data.count} onPageChange={setPage} />
      )}
    </section>
  )
}

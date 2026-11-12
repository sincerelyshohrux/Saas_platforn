import { useTranslation } from 'react-i18next'

import { Badge } from '@/shared/ui/Badge'
import { Button } from '@/shared/ui/Button'
import { cn } from '@/shared/ui/cn'
import { Skeleton } from '@/shared/ui/Skeleton'
import { formatMoney } from '@/shared/utils/money'

import type { Product, ProductOrdering } from '../types'
import { StockLevel } from './StockLevel'

export type ProductAction = 'edit' | 'add' | 'adjust' | 'toggle'
type SortKey = 'code' | 'name' | 'price' | 'stock'

function SortHeader({
  label,
  field,
  ordering,
  onSort,
  className,
}: {
  label: string
  field: SortKey
  ordering: ProductOrdering
  onSort: (value: ProductOrdering) => void
  className?: string
}) {
  const { t } = useTranslation()
  const active = ordering === field || ordering === `-${field}`
  const descending = ordering === `-${field}`
  return (
    <th
      scope="col"
      aria-sort={active ? (descending ? 'descending' : 'ascending') : 'none'}
      className={cn('px-4 py-3', className)}
    >
      <button
        type="button"
        onClick={() => onSort((active && !descending ? `-${field}` : field) as ProductOrdering)}
        className="inline-flex items-center gap-1 font-semibold whitespace-nowrap hover:text-fg"
        aria-label={t('common.sort_by', { column: label })}
      >
        {label}
        <span aria-hidden="true" className="text-xs">
          {active ? (descending ? '▼' : '▲') : '↕'}
        </span>
      </button>
    </th>
  )
}

function Thumb({ product }: { product: Product }) {
  return (
    <div className="flex size-10 shrink-0 items-center justify-center overflow-hidden rounded-lg bg-subtle text-xs font-semibold text-muted">
      {product.thumbnail_url ? (
        <img src={product.thumbnail_url} alt="" loading="lazy" className="size-full object-cover" />
      ) : (
        product.code.slice(0, 2).toUpperCase()
      )}
    </div>
  )
}

export function ProductsTable({
  products,
  loading,
  ordering,
  canEdit,
  onSort,
  onAction,
  selected,
  onSelect,
}: {
  products: readonly Product[]
  loading: boolean
  ordering: ProductOrdering
  canEdit: boolean
  onSort: (value: ProductOrdering) => void
  onAction: (action: ProductAction, product: Product) => void
  /** Bulk selection (shop admin): ids of selected products. */
  selected?: ReadonlySet<string>
  onSelect?: (ids: string[], checked: boolean) => void
}) {
  const { t } = useTranslation()
  const selectable = Boolean(selected && onSelect)
  const columns = (canEdit ? 7 : 5) + (selectable ? 1 : 0)
  const pageIds = products.map((product) => product.id)
  const allChecked = pageIds.length > 0 && pageIds.every((id) => selected?.has(id))

  return (
    <div className="overflow-x-auto">
      <table className="w-full min-w-[880px] text-left text-sm">
        <thead className="table-head">
          <tr>
            {selectable && (
              <th scope="col" className="w-10 px-4 py-3">
                <input
                  type="checkbox"
                  className="size-4"
                  aria-label={t('products.select_page')}
                  checked={allChecked}
                  onChange={(event) => onSelect?.(pageIds, event.target.checked)}
                />
              </th>
            )}
            <SortHeader label={t('products.col_product')} field="name" ordering={ordering} onSort={onSort} />
            <SortHeader label={t('products.code')} field="code" ordering={ordering} onSort={onSort} />
            <SortHeader
              label={t('products.price')}
              field="price"
              ordering={ordering}
              onSort={onSort}
              className="text-right"
            />
            {canEdit && (
              <th scope="col" className="px-4 py-3 text-right font-semibold">
                {t('products.cost_price')}
              </th>
            )}
            <SortHeader label={t('products.stock')} field="stock" ordering={ordering} onSort={onSort} />
            <th scope="col" className="px-4 py-3 font-semibold">
              {t('products.status')}
            </th>
            {canEdit && (
              <th scope="col" className="px-4 py-3 text-right font-semibold">
                {t('common.actions')}
              </th>
            )}
          </tr>
        </thead>
        <tbody className="divide-y divide-line">
          {loading
            ? Array.from({ length: 8 }, (_, row) => (
                <tr key={row}>
                  {Array.from({ length: columns }, (__, cell) => (
                    <td key={cell} className="px-4 py-3">
                      <Skeleton className="h-6" />
                    </td>
                  ))}
                </tr>
              ))
            : products.map((product) => (
                <tr
                  key={product.id}
                  className={cn(
                    'hover:bg-subtle',
                    !product.is_active && 'opacity-60',
                    selected?.has(product.id) && 'bg-brand-500/8',
                  )}
                >
                  {selectable && (
                    <td className="px-4 py-2">
                      <input
                        type="checkbox"
                        className="size-4"
                        aria-label={t('products.select_one', { name: product.name })}
                        checked={selected?.has(product.id) ?? false}
                        onChange={(event) => onSelect?.([product.id], event.target.checked)}
                      />
                    </td>
                  )}
                  <td className="px-4 py-2">
                    <div className="flex items-center gap-3">
                      <Thumb product={product} />
                      <div className="min-w-0">
                        <p className="truncate font-medium">{product.name}</p>
                        <p className="text-xs text-muted">
                          {t(`units.${product.unit}`)}
                          {product.category && <> · {product.category.name}</>}
                        </p>
                      </div>
                    </div>
                  </td>
                  <td className="px-4 py-2 font-mono text-xs">{product.code}</td>
                  <td className="px-4 py-2 text-right whitespace-nowrap tabular-nums">
                    {formatMoney(product.price)}
                  </td>
                  {canEdit && (
                    <td className="px-4 py-2 text-right whitespace-nowrap text-muted tabular-nums">
                      {product.cost_price && Number(product.cost_price) > 0 ? (
                        formatMoney(product.cost_price)
                      ) : (
                        <span title={t('products.cost_missing')}>
                          <Badge tone="warning">{t('products.cost_missing_short')}</Badge>
                        </span>
                      )}
                    </td>
                  )}
                  <td className="px-4 py-2">
                    <StockLevel product={product} />
                  </td>
                  <td className="px-4 py-2">
                    {!product.is_active ? (
                      <Badge>{t('products.inactive')}</Badge>
                    ) : Number(product.stock) <= 0 ? (
                      <Badge tone="danger">{t('products.out_of_stock')}</Badge>
                    ) : product.is_low_stock ? (
                      <Badge tone="warning">{t('products.low_stock')}</Badge>
                    ) : (
                      <Badge tone="success">{t('products.in_stock')}</Badge>
                    )}
                  </td>
                  {canEdit && (
                    <td className="px-4 py-2">
                      <div className="flex justify-end gap-1">
                        <Button
                          size="sm"
                          variant="secondary"
                          onClick={() => onAction('add', product)}
                          disabled={!product.is_active}
                          aria-label={t('products.add_stock_for', { name: product.name })}
                        >
                          + {t('products.receive')}
                        </Button>
                        <Button
                          size="sm"
                          variant="ghost"
                          onClick={() => onAction('adjust', product)}
                          disabled={!product.is_active}
                        >
                          {t('products.adjust')}
                        </Button>
                        <Button size="sm" variant="ghost" onClick={() => onAction('edit', product)}>
                          {t('products.edit')}
                        </Button>
                        <Button
                          size="sm"
                          variant="ghost"
                          className={product.is_active ? 'text-red-600 dark:text-red-400' : undefined}
                          onClick={() => onAction('toggle', product)}
                        >
                          {product.is_active ? t('products.deactivate') : t('products.activate')}
                        </Button>
                      </div>
                    </td>
                  )}
                </tr>
              ))}
        </tbody>
      </table>
    </div>
  )
}

import { useState } from 'react'
import { useTranslation } from 'react-i18next'

import { ProductCombobox } from '@/features/products/components/ProductCombobox'
import { useStockMovements } from '@/features/products/hooks'
import type { MovementKind, ProductSearchResult, StockMovementParams } from '@/features/products/types'
import { Alert } from '@/shared/ui/Alert'
import { Badge } from '@/shared/ui/Badge'
import { Button } from '@/shared/ui/Button'
import { cn } from '@/shared/ui/cn'
import { EmptyState } from '@/shared/ui/EmptyState'
import { Input } from '@/shared/ui/Input'
import { Select } from '@/shared/ui/Select'
import { Skeleton } from '@/shared/ui/Skeleton'
import { formatDateTime } from '@/shared/utils/date'
import { formatQuantity } from '@/shared/utils/quantity'

const KINDS: readonly MovementKind[] = ['IN', 'SALE', 'BONUS', 'CANCEL', 'RETURN', 'ADJUST']
const KIND_TONE: Record<MovementKind, 'success' | 'info' | 'warning' | 'neutral' | 'danger'> = {
  IN: 'success',
  SALE: 'info',
  BONUS: 'warning',
  CANCEL: 'neutral',
  RETURN: 'neutral',
  ADJUST: 'danger',
}

export default function StockMovementsPage() {
  const { t } = useTranslation()
  const [product, setProduct] = useState<ProductSearchResult | null>(null)
  const [kind, setKind] = useState<MovementKind | ''>('')
  const [dateFrom, setDateFrom] = useState('')
  const [dateTo, setDateTo] = useState('')

  const params: StockMovementParams = {
    product: product?.id,
    kind: kind || undefined,
    date_from: dateFrom || undefined,
    date_to: dateTo || undefined,
  }
  const movements = useStockMovements(params)
  const rows = movements.data?.pages.flatMap((page) => page.results) ?? []

  return (
    <div className="flex flex-col gap-6">
      <header>
        <h1 className="text-2xl font-semibold tracking-tight sm:text-3xl">{t('stock.title')}</h1>
        <p className="text-sm text-muted">{t('stock.subtitle')}</p>
      </header>

      <section className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
        <ProductCombobox label={t('products.product')} selected={product} onSelect={setProduct} />
        <Select
          label={t('stock.kind')}
          placeholder={t('common.all')}
          options={KINDS.map((value) => ({ value, label: t(`stock.kind_${value}`) }))}
          value={kind}
          onChange={(event) => setKind(event.target.value as MovementKind | '')}
        />
        <Input
          label={t('stock.date_from')}
          type="date"
          value={dateFrom}
          onChange={(e) => setDateFrom(e.target.value)}
        />
        <Input
          label={t('stock.date_to')}
          type="date"
          value={dateTo}
          onChange={(e) => setDateTo(e.target.value)}
        />
      </section>

      <section className="card">
        {movements.isError ? (
          <div className="p-4">
            <Alert tone="error">{t('common.load_error')}</Alert>
          </div>
        ) : !movements.isPending && rows.length === 0 ? (
          <EmptyState title={t('stock.empty')} />
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full min-w-[820px] text-left text-sm">
              <thead className="table-head">
                <tr>
                  <th scope="col" className="px-4 py-3 font-semibold">
                    {t('stock.date')}
                  </th>
                  <th scope="col" className="px-4 py-3 font-semibold">
                    {t('products.product')}
                  </th>
                  <th scope="col" className="px-4 py-3 font-semibold">
                    {t('stock.kind')}
                  </th>
                  <th scope="col" className="px-4 py-3 text-right font-semibold">
                    {t('stock.change')}
                  </th>
                  <th scope="col" className="px-4 py-3 text-right font-semibold">
                    {t('stock.balance')}
                  </th>
                  <th scope="col" className="px-4 py-3 font-semibold">
                    {t('stock.note')}
                  </th>
                  <th scope="col" className="px-4 py-3 font-semibold">
                    {t('stock.by')}
                  </th>
                </tr>
              </thead>
              <tbody className="divide-y divide-line">
                {movements.isPending
                  ? Array.from({ length: 8 }, (_, row) => (
                      <tr key={row}>
                        {Array.from({ length: 7 }, (__, cell) => (
                          <td key={cell} className="px-4 py-3">
                            <Skeleton className="h-5" />
                          </td>
                        ))}
                      </tr>
                    ))
                  : rows.map((row) => {
                      const negative = row.quantity.startsWith('-')
                      return (
                        <tr key={row.id}>
                          <td className="px-4 py-2 whitespace-nowrap">{formatDateTime(row.created_at)}</td>
                          <td className="px-4 py-2">
                            <span className="font-mono text-xs text-muted">{row.product_code}</span>{' '}
                            {row.product_name}
                          </td>
                          <td className="px-4 py-2">
                            <Badge tone={KIND_TONE[row.kind]}>{t(`stock.kind_${row.kind}`)}</Badge>
                          </td>
                          <td
                            className={cn(
                              'px-4 py-2 text-right font-semibold whitespace-nowrap tabular-nums',
                              negative
                                ? 'text-red-600 dark:text-red-400'
                                : 'text-emerald-600 dark:text-emerald-400',
                            )}
                          >
                            {negative ? '−' : '+'}
                            {formatQuantity(row.quantity.replace('-', ''), row.unit)}
                          </td>
                          <td className="px-4 py-2 text-right whitespace-nowrap tabular-nums">
                            {formatQuantity(row.balance_after, row.unit)}
                          </td>
                          <td className="max-w-64 truncate px-4 py-2 text-muted" title={row.note}>
                            {row.note || '—'}
                          </td>
                          <td className="px-4 py-2 whitespace-nowrap">{row.created_by_name ?? '—'}</td>
                        </tr>
                      )
                    })}
              </tbody>
            </table>
            {movements.hasNextPage && (
              <div className="flex justify-center border-t border-line p-3 ">
                <Button
                  variant="secondary"
                  size="sm"
                  loading={movements.isFetchingNextPage}
                  onClick={() => void movements.fetchNextPage()}
                >
                  {t('stock.load_more')}
                </Button>
              </div>
            )}
          </div>
        )}
      </section>
    </div>
  )
}

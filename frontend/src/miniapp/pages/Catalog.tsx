import { useInfiniteQuery, useQuery } from '@tanstack/react-query'
import { useState } from 'react'
import { useTranslation } from 'react-i18next'

import { useDebounce } from '@/shared/hooks/useDebounce'
import { cn } from '@/shared/ui/cn'
import { EmptyState } from '@/shared/ui/EmptyState'
import { IconBox, IconSearch } from '@/shared/ui/icons'
import { Skeleton } from '@/shared/ui/Skeleton'
import { formatMoney } from '@/shared/utils/money'

import { getCategories, getProducts, type TmaProduct } from '../api'
import { Stepper } from '../components'

function ProductCard({ product }: { product: TmaProduct }) {
  const { t } = useTranslation()
  return (
    <article className="card flex flex-col overflow-hidden" data-testid="tma-product">
      <div className="relative aspect-square bg-subtle">
        {product.thumbnail_url ? (
          <img src={product.thumbnail_url} alt="" loading="lazy" className="size-full object-cover" />
        ) : (
          <span className="flex size-full items-center justify-center text-faint">
            <IconBox size={32} />
          </span>
        )}
        {!product.in_stock && (
          <span className="absolute top-2 left-2 rounded-md bg-black/70 px-2 py-0.5 text-[11px] text-white">
            {t('tma.out_of_stock')}
          </span>
        )}
      </div>
      <div className="flex flex-1 flex-col gap-2 p-2.5">
        <p className="line-clamp-2 text-sm leading-snug font-medium">{product.name}</p>
        <p className="mt-auto text-sm font-semibold tabular-nums">
          {formatMoney(product.price)}
          <span className="font-normal text-faint"> / {t(`units.${product.unit}`)}</span>
        </p>
        <Stepper product={product} />
      </div>
    </article>
  )
}

export function CatalogPage() {
  const { t } = useTranslation()
  const [search, setSearch] = useState('')
  const [category, setCategory] = useState<string | undefined>()
  const debounced = useDebounce(search.trim(), 300)
  const categories = useQuery({ queryKey: ['tma', 'categories'], queryFn: getCategories, staleTime: 300_000 })
  const products = useInfiniteQuery({
    queryKey: ['tma', 'products', debounced, category],
    queryFn: ({ pageParam }) => getProducts({ page: pageParam, search: debounced, category }),
    initialPageParam: 1,
    getNextPageParam: (last, pages) => (last.next ? pages.length + 1 : undefined),
  })
  const rows = products.data?.pages.flatMap((page) => page.results) ?? []

  return (
    <div className="flex flex-col gap-3">
      <label className="relative block">
        <span className="pointer-events-none absolute top-1/2 left-3 -translate-y-1/2 text-faint">
          <IconSearch size={16} />
        </span>
        <input
          type="search"
          className="h-11 w-full rounded-xl border border-line bg-field pr-3 pl-9 text-sm outline-none focus:border-brand-500"
          placeholder={t('tma.search')}
          value={search}
          onChange={(event) => setSearch(event.target.value)}
        />
      </label>
      {categories.data && categories.data.length > 0 && (
        <div className="-mx-4 flex gap-2 overflow-x-auto px-4 pb-1">
          {[{ id: undefined, name: t('tma.all') }, ...categories.data].map((item) => (
            <button
              key={item.id ?? 'all'}
              type="button"
              onClick={() => setCategory(item.id)}
              className={cn(
                'h-8 shrink-0 rounded-full border px-3 text-xs font-medium whitespace-nowrap',
                category === item.id
                  ? 'border-brand-500 bg-brand-500 text-white'
                  : 'border-line bg-field text-muted',
              )}
            >
              {item.name}
            </button>
          ))}
        </div>
      )}
      {products.isPending ? (
        <div className="grid grid-cols-2 gap-3">
          {Array.from({ length: 6 }, (_, index) => (
            <Skeleton key={index} className="h-60" />
          ))}
        </div>
      ) : rows.length === 0 ? (
        <EmptyState icon={<IconBox />} title={t('tma.no_products')} />
      ) : (
        <div className="grid grid-cols-2 gap-3">
          {rows.map((product) => (
            <ProductCard key={product.id} product={product} />
          ))}
        </div>
      )}
      {products.hasNextPage && (
        <button
          type="button"
          className="h-10 rounded-xl border border-line text-sm text-muted"
          disabled={products.isFetchingNextPage}
          onClick={() => void products.fetchNextPage()}
        >
          {products.isFetchingNextPage ? t('common.loading') : t('tma.more')}
        </button>
      )}
    </div>
  )
}

import { useEffect, useState } from 'react'
import { BulkRuleModal } from '@/features/bonuses/components/BulkRuleModal'
import { useTranslation } from 'react-i18next'
import { useSearchParams } from 'react-router'

import { useAuthStore } from '@/features/auth/store'
import { toApiError } from '@/shared/api/errors'
import { useDebounce } from '@/shared/hooks/useDebounce'
import { errorMessage } from '@/shared/i18n'
import { Alert } from '@/shared/ui/Alert'
import { Button } from '@/shared/ui/Button'
import { ConfirmDialog } from '@/shared/ui/ConfirmDialog'
import { EmptyState } from '@/shared/ui/EmptyState'
import { Input } from '@/shared/ui/Input'
import { Pagination } from '@/shared/ui/Pagination'
import { Select } from '@/shared/ui/Select'
import {
  IconAlert,
  IconBox,
  IconGift,
  IconGrid,
  IconLayers,
  IconList,
  IconUpload,
  IconWallet,
} from '@/shared/ui/icons'
import { PageHeader } from '@/shared/ui/PageHeader'
import { Segmented } from '@/shared/ui/Segmented'
import { StatCard } from '@/shared/ui/StatCard'
import { formatMoney } from '@/shared/utils/money'
import { formatQuantity } from '@/shared/utils/quantity'

import { CategoriesModal } from '../components/CategoriesModal'
import { ImportDialog } from '../components/ImportDialog'
import { ProductGrid } from '../components/ProductGrid'
import { ProductFormModal } from '../components/ProductFormModal'
import { ProductsTable, type ProductAction } from '../components/ProductsTable'
import { AddStockModal, AdjustStockModal } from '../components/StockModals'
import { useBulkSetCategory, useCatalogStats, useCategories, useProducts, useUpdateProduct } from '../hooks'
import type { Product, ProductListParams, ProductOrdering, StockFilter } from '../types'

const PAGE_SIZE = 25
const ORDERINGS: readonly ProductOrdering[] = [
  'code',
  '-code',
  'name',
  '-name',
  'price',
  '-price',
  'stock',
  '-stock',
  'created_at',
  '-created_at',
]
const STOCK_FILTERS: readonly StockFilter[] = ['in', 'out', 'low']

function pick<T extends string>(value: string | null, allowed: readonly T[]): T | undefined {
  return allowed.find((item) => item === value)
}

function stockParams(filter: StockFilter | undefined): Pick<ProductListParams, 'in_stock' | 'low_stock'> {
  if (filter === 'in') return { in_stock: 'true' }
  if (filter === 'out') return { in_stock: 'false' }
  if (filter === 'low') return { low_stock: 'true' }
  return {}
}

function KpiStrip({ onFilter }: { onFilter: (filter: StockFilter) => void }) {
  const { t } = useTranslation()
  const stats = useCatalogStats()
  const data = stats.data
  return (
    <section className="grid grid-cols-2 gap-3 sm:gap-4 xl:grid-cols-4" aria-label={t('products.kpi_label')}>
      <StatCard
        label={t('products.kpi_value')}
        value={data ? formatMoney(data.stock_value_at_cost) : '—'}
        loading={stats.isPending}
        icon={<IconWallet size={16} />}
      />
      <StatCard
        label={t('products.kpi_units')}
        value={data ? formatQuantity(data.units_in_stock) : '—'}
        loading={stats.isPending}
        icon={<IconLayers size={16} />}
      />
      <StatCard
        label={t('products.kpi_out')}
        value={data?.out_of_stock_count ?? '—'}
        tone={data?.out_of_stock_count ? 'danger' : 'default'}
        loading={stats.isPending}
        icon={<IconBox size={16} />}
        onClick={() => onFilter('out')}
      />
      <StatCard
        label={t('products.kpi_low')}
        value={data?.low_stock_count ?? '—'}
        tone={data?.low_stock_count ? 'warning' : 'default'}
        loading={stats.isPending}
        icon={<IconAlert size={16} />}
        onClick={() => onFilter('low')}
      />
    </section>
  )
}

export default function ProductsPage() {
  const { t } = useTranslation()
  const isAdmin = useAuthStore((state) => state.user?.role === 'SHOP_ADMIN')
  const readOnly = useAuthStore((state) => Boolean(state.user?.subscription_read_only))
  const canEdit = isAdmin && !readOnly
  const [searchParams, setSearchParams] = useSearchParams()
  const [searchText, setSearchText] = useState(searchParams.get('search') ?? '')
  const search = useDebounce(searchText.trim(), 300)

  const page = Math.max(1, Number(searchParams.get('page')) || 1)
  const ordering = pick(searchParams.get('ordering'), ORDERINGS) ?? 'code'
  const stockFilter = pick(searchParams.get('stock'), STOCK_FILTERS)
  const status = pick(searchParams.get('is_active'), ['true', 'false'] as const)
  const view = pick(searchParams.get('view'), ['table', 'grid'] as const) ?? 'table'
  const category = searchParams.get('category') ?? undefined
  const categories = useCategories()
  const params: ProductListParams = {
    page,
    page_size: PAGE_SIZE,
    search: search || undefined,
    is_active: status,
    category,
    ordering,
    ...stockParams(stockFilter),
  }
  const products = useProducts(params)

  function updateParams(patch: Record<string, string | undefined>, resetPage = true) {
    setSearchParams(
      (prev) => {
        const next = new URLSearchParams(prev)
        for (const [key, value] of Object.entries(patch)) {
          if (value) next.set(key, value)
          else next.delete(key)
        }
        if (resetPage) next.delete('page')
        return next
      },
      { replace: true },
    )
  }

  useEffect(() => {
    setSearchParams(
      (prev) => {
        if ((prev.get('search') ?? '') === search) return prev
        const next = new URLSearchParams(prev)
        if (search) next.set('search', search)
        else next.delete('search')
        next.delete('page')
        return next
      },
      { replace: true },
    )
  }, [search, setSearchParams])

  const [formOpen, setFormOpen] = useState(false)
  const [editing, setEditing] = useState<Product | null>(null)
  const [importOpen, setImportOpen] = useState(false)
  const [addOpen, setAddOpen] = useState(false)
  const [addFor, setAddFor] = useState<Product | null>(null)
  const [adjusting, setAdjusting] = useState<Product | null>(null)
  const [toggling, setToggling] = useState<Product | null>(null)
  const [toggleError, setToggleError] = useState<string | null>(null)
  const update = useUpdateProduct()
  const [categoriesOpen, setCategoriesOpen] = useState(false)
  const [selected, setSelected] = useState<ReadonlyMap<string, Product>>(new Map())
  const [bonusOpen, setBonusOpen] = useState(false)
  const [bulkCategory, setBulkCategory] = useState('')
  const [bulkMessage, setBulkMessage] = useState<string | null>(null)
  const bulkSet = useBulkSetCategory()

  function onSelect(ids: string[], checked: boolean) {
    setBulkMessage(null)
    setSelected((prev) => {
      const next = new Map(prev)
      for (const id of ids) {
        const product = products.data?.results.find((item) => item.id === id)
        if (checked && product) next.set(id, product)
        else next.delete(id)
      }
      return next
    })
  }

  async function applyCategory() {
    if (!bulkCategory) return
    const categoryId = bulkCategory === 'none' ? null : bulkCategory
    const updated = await bulkSet.mutateAsync({ ids: [...selected.keys()], categoryId })
    setBulkMessage(t('products.bulk_category_done', { count: updated }))
    setSelected(new Map())
    setBulkCategory('')
  }

  function onAction(action: ProductAction, product: Product) {
    if (action === 'edit') {
      setEditing(product)
      setFormOpen(true)
    } else if (action === 'add') {
      setAddFor(product)
      setAddOpen(true)
    } else if (action === 'adjust') setAdjusting(product)
    else {
      setToggleError(null)
      setToggling(product)
    }
  }

  async function confirmToggle() {
    if (!toggling) return
    try {
      await update.mutateAsync({ id: toggling.id, input: { is_active: !toggling.is_active } })
      setToggling(null)
    } catch (error) {
      const apiError = toApiError(error)
      setToggleError(errorMessage(apiError.code, apiError.message))
    }
  }

  const hasFilters = Boolean(search || status || stockFilter || category)

  return (
    <div className="flex flex-col gap-6">
      <PageHeader
        title={t('products.title')}
        subtitle={t('products.subtitle')}
        actions={
          canEdit ? (
            <>
              <Button variant="secondary" onClick={() => setCategoriesOpen(true)}>
                <IconLayers size={16} /> {t('products.categories')}
              </Button>
              <Button variant="secondary" onClick={() => setImportOpen(true)}>
                <IconUpload size={16} /> {t('products.import')}
              </Button>
              <Button
                variant="secondary"
                onClick={() => {
                  setAddFor(null)
                  setAddOpen(true)
                }}
              >
                + {t('products.receive')}
              </Button>
              <Button
                onClick={() => {
                  setEditing(null)
                  setFormOpen(true)
                }}
              >
                + {t('products.create')}
              </Button>
            </>
          ) : undefined
        }
      />

      {isAdmin && <KpiStrip onFilter={(filter) => updateParams({ stock: filter })} />}

      <section className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
        <Input
          label={t('common.search')}
          type="search"
          placeholder={t('products.search_code_or_name')}
          value={searchText}
          onChange={(event) => setSearchText(event.target.value)}
        />
        <Select
          label={t('products.category')}
          placeholder={t('common.all')}
          options={[
            { value: 'none', label: t('products.no_category') },
            ...(categories.data ?? []).map((item) => ({ value: item.id, label: item.name })),
          ]}
          value={category ?? ''}
          onChange={(event) => updateParams({ category: event.target.value || undefined })}
        />
        <Select
          label={t('products.filter_stock')}
          placeholder={t('common.all')}
          options={STOCK_FILTERS.map((value) => ({ value, label: t(`products.stock_${value}`) }))}
          value={stockFilter ?? ''}
          onChange={(event) => updateParams({ stock: event.target.value || undefined })}
        />
        {isAdmin && (
          <Select
            label={t('products.filter_status')}
            placeholder={t('common.all')}
            options={[
              { value: 'true', label: t('products.active') },
              { value: 'false', label: t('products.inactive') },
            ]}
            value={status ?? ''}
            onChange={(event) => updateParams({ is_active: event.target.value || undefined })}
          />
        )}
      </section>

      {bulkMessage && <Alert tone="success">{bulkMessage}</Alert>}
      {canEdit && selected.size > 0 && (
        <section
          className="card sticky top-2 z-10 flex flex-wrap items-end gap-3 px-4 py-3"
          aria-label={t('products.bulk_bar')}
        >
          <p className="self-center text-sm font-medium">
            {t('products.selected_count', { count: selected.size })}
          </p>
          <div className="w-48">
            <Select
              label={t('products.bulk_category')}
              placeholder={t('products.choose')}
              options={[
                { value: 'none', label: t('products.no_category') },
                ...(categories.data ?? []).map((item) => ({ value: item.id, label: item.name })),
              ]}
              value={bulkCategory}
              onChange={(event) => setBulkCategory(event.target.value)}
            />
          </div>
          <Button
            variant="secondary"
            disabled={!bulkCategory}
            loading={bulkSet.isPending}
            onClick={() => void applyCategory()}
          >
            {t('products.apply')}
          </Button>
          <Button onClick={() => setBonusOpen(true)}>
            <IconGift size={16} /> {t('products.bulk_bonus')}
          </Button>
          <Button variant="ghost" onClick={() => setSelected(new Map())}>
            {t('products.clear_selection')}
          </Button>
        </section>
      )}

      <section className="card overflow-hidden">
        <div className="flex flex-wrap items-center justify-between gap-3 border-b border-line px-4 py-3">
          <p className="text-xs text-muted">
            {products.data ? t('products.count', { count: products.data.count }) : '\u00a0'}
          </p>
          <Segmented
            label={t('products.view')}
            value={view}
            onChange={(value) => updateParams({ view: value === 'table' ? undefined : value }, false)}
            options={[
              { value: 'table', label: <IconList size={14} />, title: t('products.view_table') },
              { value: 'grid', label: <IconGrid size={14} />, title: t('products.view_grid') },
            ]}
          />
        </div>
        {products.isError ? (
          <div className="flex flex-col items-start gap-3 p-4">
            <Alert tone="error">{t('common.load_error')}</Alert>
            <Button variant="secondary" size="sm" onClick={() => void products.refetch()}>
              {t('common.retry')}
            </Button>
          </div>
        ) : !products.isPending && products.data.count === 0 ? (
          <EmptyState
            title={hasFilters ? t('products.empty_filtered') : t('products.empty_title')}
            text={hasFilters ? undefined : t('products.empty_text')}
            action={
              !hasFilters &&
              canEdit && (
                <div className="flex gap-2">
                  <Button variant="secondary" onClick={() => setImportOpen(true)}>
                    {t('products.import')}
                  </Button>
                  <Button onClick={() => setFormOpen(true)}>+ {t('products.create')}</Button>
                </div>
              )
            }
          />
        ) : (
          <>
            {view === 'grid' ? (
              <ProductGrid
                products={products.data?.results ?? []}
                loading={products.isPending}
                canEdit={canEdit}
                onAction={onAction}
              />
            ) : (
              <ProductsTable
                products={products.data?.results ?? []}
                loading={products.isPending}
                ordering={ordering}
                canEdit={canEdit}
                onSort={(value) => updateParams({ ordering: value })}
                onAction={onAction}
                selected={canEdit ? new Set(selected.keys()) : undefined}
                onSelect={canEdit ? onSelect : undefined}
              />
            )}
            {products.data && (
              <div className="border-t border-line px-3 ">
                <Pagination
                  page={page}
                  pageSize={PAGE_SIZE}
                  count={products.data.count}
                  onPageChange={(next) => updateParams({ page: String(next) }, false)}
                />
              </div>
            )}
          </>
        )}
      </section>

      <ProductFormModal open={formOpen} product={editing} onClose={() => setFormOpen(false)} />
      <ImportDialog open={importOpen} onClose={() => setImportOpen(false)} />
      <CategoriesModal open={categoriesOpen} onClose={() => setCategoriesOpen(false)} />
      <BulkRuleModal
        open={bonusOpen}
        initialProducts={[...selected.values()]}
        onClose={(created) => {
          setBonusOpen(false)
          if (created) setSelected(new Map())
        }}
      />
      <AddStockModal open={addOpen} initialProduct={addFor} onClose={() => setAddOpen(false)} />
      <AdjustStockModal product={adjusting} onClose={() => setAdjusting(null)} />
      <ConfirmDialog
        open={toggling !== null}
        title={toggling?.is_active ? t('products.deactivate_title') : t('products.activate_title')}
        tone={toggling?.is_active ? 'danger' : 'primary'}
        confirmLabel={toggling?.is_active ? t('products.deactivate') : t('products.activate')}
        pending={update.isPending}
        onConfirm={() => void confirmToggle()}
        onClose={() => setToggling(null)}
      >
        {toggleError && (
          <div className="mb-3">
            <Alert tone="error">{toggleError}</Alert>
          </div>
        )}
        {toggling &&
          (toggling.is_active
            ? t('products.deactivate_text', { name: toggling.name })
            : t('products.activate_text', { name: toggling.name }))}
      </ConfirmDialog>
    </div>
  )
}

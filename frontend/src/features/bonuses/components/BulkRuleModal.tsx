import { useState } from 'react'
import { useTranslation } from 'react-i18next'

import { useCategories, useProducts } from '@/features/products/hooks'
import { toApiError } from '@/shared/api/errors'
import { useDebounce } from '@/shared/hooks/useDebounce'
import { errorMessage } from '@/shared/i18n'
import { Alert } from '@/shared/ui/Alert'
import { Button } from '@/shared/ui/Button'
import { cn } from '@/shared/ui/cn'
import { Input } from '@/shared/ui/Input'
import { Modal } from '@/shared/ui/Modal'
import { Segmented } from '@/shared/ui/Segmented'
import { Select } from '@/shared/ui/Select'
import { Skeleton } from '@/shared/ui/Skeleton'
import { fromLocalInput } from '@/shared/utils/date'
import { parseQuantityInput } from '@/shared/utils/quantity'

import { useBulkCreateRules } from '../hooks'
import { TIER_TEMPLATES, tiersLabel } from '../templates'
import type { BulkResult, BulkTarget, TierInput } from '../types'
import { exampleBonus, fromMilli, toMilli } from '../utils'

export interface PickedProduct {
  id: string
  code: string
  name: string
}

const MAX_TIERS = 10
const PICKER_PAGE = 50

/**
 * One form for many rules: choose many products (or a category, or everything), one or more tiers,
 * optional budget and period → the server creates every rule in one transaction.
 */
export function BulkRuleModal({
  open,
  initialProducts = [],
  onClose,
}: {
  open: boolean
  initialProducts?: readonly PickedProduct[]
  onClose: (created: boolean) => void
}) {
  return open ? <BulkRuleForm initialProducts={initialProducts} onClose={onClose} /> : null
}

function BulkRuleForm({
  initialProducts,
  onClose,
}: {
  initialProducts: readonly PickedProduct[]
  onClose: (created: boolean) => void
}) {
  const { t } = useTranslation()
  const mutation = useBulkCreateRules()
  const categories = useCategories()
  const [target, setTarget] = useState<BulkTarget>(initialProducts.length ? 'products' : 'category')
  const [picked, setPicked] = useState<ReadonlyMap<string, PickedProduct>>(
    new Map(initialProducts.map((product) => [product.id, product])),
  )
  const [categoryId, setCategoryId] = useState('')
  const [tiers, setTiers] = useState<TierInput[]>(TIER_TEMPLATES[0]?.tiers ?? [])
  const [limited, setLimited] = useState(false)
  const [budget, setBudget] = useState('')
  const [startsAt, setStartsAt] = useState('')
  const [endsAt, setEndsAt] = useState('')
  const [replace, setReplace] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [result, setResult] = useState<BulkResult | null>(null)

  const parsedTiers = tiers.map((tier) => ({
    buy: parseQuantityInput(tier.buy_qty, 'dona'),
    bonus: parseQuantityInput(tier.bonus_qty, 'dona'),
    repeatable: tier.is_repeatable,
  }))
  const tiersValid =
    parsedTiers.length > 0 &&
    parsedTiers.every((tier) => tier.buy && tier.bonus) &&
    new Set(parsedTiers.map((tier) => tier.buy)).size === parsedTiers.length
  const budgetQty = limited ? parseQuantityInput(budget, 'dona') : null
  const preview = tiersValid
    ? ['10', '25', '60'].map((quantity) => {
        const milli = exampleBonus(
          quantity,
          parsedTiers.map((tier) => ({
            buy: toMilli(tier.buy ?? '0'),
            bonus: toMilli(tier.bonus ?? '0'),
            repeatable: tier.repeatable,
          })),
        )
        return { quantity, bonus: fromMilli(milli) }
      })
    : []

  const targetCount = target === 'products' ? picked.size : target === 'category' ? (categoryId ? 1 : 0) : 1
  const canSubmit = tiersValid && targetCount > 0 && (!limited || budgetQty !== null)

  async function submit() {
    if (!canSubmit) return
    setError(null)
    try {
      const response = await mutation.mutateAsync({
        target,
        product_ids: target === 'products' ? [...picked.keys()] : [],
        category_id: target === 'category' ? categoryId : null,
        tiers: parsedTiers.map((tier) => ({
          buy_qty: tier.buy ?? '',
          bonus_qty: tier.bonus ?? '',
          is_repeatable: tier.repeatable,
        })),
        budget_total: budgetQty,
        starts_at: fromLocalInput(startsAt),
        ends_at: fromLocalInput(endsAt),
        is_active: true,
        replace_existing: replace,
      })
      setResult(response)
    } catch (err) {
      const apiError = toApiError(err)
      const messages = Object.values(apiError.fields).flat()
      setError(messages.length ? messages.join(' ') : errorMessage(apiError.code, apiError.message))
    }
  }

  if (result) {
    return (
      <Modal
        open
        title={t('bonuses.bulk_title')}
        onClose={() => onClose(result.created > 0)}
        footer={<Button onClick={() => onClose(result.created > 0)}>{t('common.close')}</Button>}
      >
        <div className="flex flex-col gap-3 text-sm" data-testid="bulk-result">
          <Alert tone={result.created > 0 ? 'success' : 'info'}>
            {t('bonuses.bulk_done', { created: result.created, replaced: result.replaced })}
          </Alert>
          {result.skipped.length > 0 && (
            <>
              <p className="text-muted">{t('bonuses.bulk_skipped', { count: result.skipped.length })}</p>
              <ul className="max-h-48 overflow-y-auto rounded-xl border border-line text-xs">
                {result.skipped.map((row) => (
                  <li key={`${row.product_id}-${row.buy_qty}`} className="border-b border-line px-3 py-1.5">
                    {row.code || t('bonuses.scope_all')} · {Number(row.buy_qty)} →
                  </li>
                ))}
              </ul>
            </>
          )}
        </div>
      </Modal>
    )
  }

  return (
    <Modal
      open
      size="lg"
      title={t('bonuses.bulk_title')}
      onClose={() => onClose(false)}
      dismissible={!mutation.isPending}
      footer={
        <>
          <Button variant="secondary" onClick={() => onClose(false)} disabled={mutation.isPending}>
            {t('common.cancel')}
          </Button>
          <Button onClick={() => void submit()} disabled={!canSubmit} loading={mutation.isPending}>
            {t('bonuses.bulk_submit', {
              count: target === 'products' ? picked.size * tiers.length : tiers.length,
            })}
          </Button>
        </>
      }
    >
      <div className="flex flex-col gap-5">
        {error && <Alert tone="error">{error}</Alert>}

        <section className="flex flex-col gap-2">
          <h3 className="text-sm font-semibold">1. {t('bonuses.bulk_step_target')}</h3>
          <Segmented
            label={t('bonuses.bulk_step_target')}
            value={target}
            onChange={setTarget}
            options={[
              { value: 'products', label: t('bonuses.target_products') },
              { value: 'category', label: t('bonuses.scope_category') },
              { value: 'all', label: t('bonuses.scope_all') },
            ]}
          />
          {target === 'products' && <ProductPicker picked={picked} onChange={setPicked} />}
          {target === 'category' && (
            <Select
              label={t('bonuses.category')}
              placeholder={t('bonuses.choose_category')}
              options={(categories.data ?? []).map((item) => ({
                value: item.id,
                label: `${item.name} (${item.products_count})`,
              }))}
              value={categoryId}
              onChange={(event) => setCategoryId(event.target.value)}
              error={categories.data?.length === 0 ? t('bonuses.no_categories_yet') : undefined}
            />
          )}
          <p className="text-xs text-faint">{t(`bonuses.target_${target}_hint`)}</p>
        </section>

        <section className="flex flex-col gap-2">
          <h3 className="text-sm font-semibold">2. {t('bonuses.bulk_step_tiers')}</h3>
          <div className="flex flex-wrap gap-2">
            {TIER_TEMPLATES.map((template) => (
              <button
                key={template.id}
                type="button"
                onClick={() => setTiers(template.tiers.map((tier) => ({ ...tier })))}
                className={cn(
                  'rounded-full border px-3 py-1 text-xs font-medium transition-colors',
                  tiersLabel(template.tiers) === tiersLabel(tiers)
                    ? 'border-brand-500 bg-brand-500/12 text-brand-700 dark:text-brand-300'
                    : 'border-line text-muted hover:text-fg',
                )}
              >
                {tiersLabel(template.tiers)}
              </button>
            ))}
          </div>
          <div className="flex flex-col gap-2">
            {tiers.map((tier, index) => (
              <div key={index} className="grid grid-cols-[1fr_1fr_auto_auto] items-end gap-2">
                <Input
                  label={index === 0 ? t('bonuses.buy_qty') : undefined}
                  aria-label={t('bonuses.buy_qty')}
                  inputMode="numeric"
                  value={tier.buy_qty}
                  onChange={(event) =>
                    setTiers(
                      tiers.map((row, i) => (i === index ? { ...row, buy_qty: event.target.value } : row)),
                    )
                  }
                />
                <Input
                  label={index === 0 ? t('bonuses.bonus_qty') : undefined}
                  aria-label={t('bonuses.bonus_qty')}
                  inputMode="numeric"
                  value={tier.bonus_qty}
                  onChange={(event) =>
                    setTiers(
                      tiers.map((row, i) => (i === index ? { ...row, bonus_qty: event.target.value } : row)),
                    )
                  }
                />
                <label className="flex h-10 items-center gap-1.5 text-xs whitespace-nowrap">
                  <input
                    type="checkbox"
                    className="size-4"
                    checked={tier.is_repeatable}
                    onChange={(event) =>
                      setTiers(
                        tiers.map((row, i) =>
                          i === index ? { ...row, is_repeatable: event.target.checked } : row,
                        ),
                      )
                    }
                  />
                  {t('bonuses.repeat_short')}
                </label>
                <Button
                  variant="ghost"
                  size="sm"
                  className="h-10"
                  aria-label={t('bonuses.remove_tier')}
                  disabled={tiers.length === 1}
                  onClick={() => setTiers(tiers.filter((_, i) => i !== index))}
                >
                  ✕
                </Button>
              </div>
            ))}
            {tiers.length < MAX_TIERS && (
              <Button
                variant="secondary"
                size="sm"
                className="self-start"
                onClick={() => setTiers([...tiers, { buy_qty: '', bonus_qty: '', is_repeatable: true }])}
              >
                + {t('bonuses.add_tier')}
              </Button>
            )}
            {!tiersValid && tiers.length > 0 && (
              <p className="text-xs text-red-500">{t('bonuses.v_tiers')}</p>
            )}
          </div>
          {preview.length > 0 && (
            <div className="rounded-xl border border-emerald-500/25 bg-emerald-500/8 px-4 py-2.5 text-sm">
              {preview.map((row) => (
                <span key={row.quantity} className="mr-4 inline-block tabular-nums">
                  {t('bonuses.preview_pair', { quantity: row.quantity, bonus: row.bonus })}
                </span>
              ))}
            </div>
          )}
        </section>

        <section className="flex flex-col gap-3">
          <h3 className="text-sm font-semibold">3. {t('bonuses.bulk_step_limits')}</h3>
          <label className="flex items-center gap-2 text-sm">
            <input
              type="checkbox"
              className="size-4"
              checked={limited}
              onChange={(event) => setLimited(event.target.checked)}
            />
            {t('bonuses.limit_budget')}
          </label>
          {limited && (
            <Input
              label={t('bonuses.budget_total')}
              hint={target === 'products' ? t('bonuses.bulk_budget_hint') : t('bonuses.budget_hint')}
              inputMode="numeric"
              value={budget}
              onChange={(event) => setBudget(event.target.value)}
              error={budget && budgetQty === null ? t('bonuses.v_quantity') : undefined}
            />
          )}
          <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
            <Input
              type="datetime-local"
              label={t('bonuses.starts_at')}
              value={startsAt}
              onChange={(event) => setStartsAt(event.target.value)}
            />
            <Input
              type="datetime-local"
              label={t('bonuses.ends_at')}
              value={endsAt}
              onChange={(event) => setEndsAt(event.target.value)}
            />
          </div>
          <label className="flex items-start gap-2 text-sm">
            <input
              type="checkbox"
              className="mt-0.5 size-4"
              checked={replace}
              onChange={(event) => setReplace(event.target.checked)}
            />
            <span>
              {t('bonuses.replace_existing')}
              <span className="block text-xs text-faint">{t('bonuses.replace_existing_hint')}</span>
            </span>
          </label>
        </section>
      </div>
    </Modal>
  )
}

/** Search + category filter + checkboxes; "select all shown" picks the whole visible page. */
function ProductPicker({
  picked,
  onChange,
}: {
  picked: ReadonlyMap<string, PickedProduct>
  onChange: (next: ReadonlyMap<string, PickedProduct>) => void
}) {
  const { t } = useTranslation()
  const [text, setText] = useState('')
  const [category, setCategory] = useState('')
  const search = useDebounce(text.trim(), 300)
  const categories = useCategories()
  const products = useProducts({
    page: 1,
    page_size: PICKER_PAGE,
    search: search || undefined,
    category: category || undefined,
    is_active: 'true',
    ordering: 'name',
  })
  const rows = products.data?.results ?? []
  const allShown = rows.length > 0 && rows.every((row) => picked.has(row.id))

  function toggle(items: PickedProduct[], checked: boolean) {
    const next = new Map(picked)
    for (const item of items) {
      if (checked) next.set(item.id, item)
      else next.delete(item.id)
    }
    onChange(next)
  }

  return (
    <div className="flex flex-col gap-2 rounded-xl border border-line p-3">
      <div className="grid grid-cols-1 gap-2 sm:grid-cols-2">
        <Input
          type="search"
          aria-label={t('common.search')}
          placeholder={t('bonuses.search_placeholder')}
          value={text}
          onChange={(event) => setText(event.target.value)}
        />
        <Select
          aria-label={t('bonuses.category')}
          placeholder={t('common.all')}
          options={[
            { value: 'none', label: t('products.no_category') },
            ...(categories.data ?? []).map((item) => ({ value: item.id, label: item.name })),
          ]}
          value={category}
          onChange={(event) => setCategory(event.target.value)}
        />
      </div>
      <div className="flex items-center justify-between text-xs">
        <label className="flex items-center gap-2">
          <input
            type="checkbox"
            className="size-4"
            checked={allShown}
            disabled={rows.length === 0}
            onChange={(event) => toggle(rows, event.target.checked)}
          />
          {t('bonuses.select_shown', { count: rows.length })}
          {products.data && products.data.count > rows.length && (
            <span className="text-faint">{t('bonuses.of_total', { count: products.data.count })}</span>
          )}
        </label>
        <span className="font-medium">
          {t('bonuses.picked', { count: picked.size })}
          {picked.size > 0 && (
            <button
              type="button"
              className="ml-2 text-brand-600 hover:underline"
              onClick={() => onChange(new Map())}
            >
              {t('products.clear_selection')}
            </button>
          )}
        </span>
      </div>
      <ul className="max-h-56 divide-y divide-line overflow-y-auto rounded-lg border border-line">
        {products.isPending ? (
          <li className="p-2">
            <Skeleton className="h-6" />
          </li>
        ) : rows.length === 0 ? (
          <li className="p-3 text-center text-xs text-faint">{t('common.empty')}</li>
        ) : (
          rows.map((row) => (
            <li key={row.id}>
              <label className="flex cursor-pointer items-center gap-2 px-3 py-1.5 text-sm hover:bg-subtle">
                <input
                  type="checkbox"
                  className="size-4"
                  checked={picked.has(row.id)}
                  onChange={(event) => toggle([row], event.target.checked)}
                />
                <span className="flex-1 truncate">{row.name}</span>
                <span className="font-mono text-xs text-faint">{row.code}</span>
                {row.category && <span className="text-xs text-faint">{row.category.name}</span>}
              </label>
            </li>
          ))
        )}
      </ul>
    </div>
  )
}

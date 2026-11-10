import { useState } from 'react'
import { useTranslation } from 'react-i18next'

import { ProductCombobox } from '@/features/products/components/ProductCombobox'
import { useCategories } from '@/features/products/hooks'
import type { ProductSearchResult } from '@/features/products/types'
import { toApiError } from '@/shared/api/errors'
import { errorMessage } from '@/shared/i18n'
import { Alert } from '@/shared/ui/Alert'
import { Button } from '@/shared/ui/Button'
import { Input } from '@/shared/ui/Input'
import { Modal } from '@/shared/ui/Modal'
import { Segmented } from '@/shared/ui/Segmented'
import { Select } from '@/shared/ui/Select'
import { fromLocalInput, toLocalInput } from '@/shared/utils/date'
import { formatQuantity, parseQuantityInput, type Unit } from '@/shared/utils/quantity'

import { useSaveBonusRule } from '../hooks'
import type { BonusRule, BonusRuleInput } from '../types'
import { exampleBonus, fromMilli, toMilli } from '../utils'

const FIELDS = [
  'product_id',
  'category_id',
  'buy_qty',
  'bonus_qty',
  'budget_total',
  'starts_at',
  'ends_at',
  'is_active',
] as const
type Field = (typeof FIELDS)[number]

/** Create (rule = null) or edit a bonus rule, with a live "what the customer gets" preview. */
export function RuleFormModal({
  open,
  rule,
  onClose,
}: {
  open: boolean
  rule: BonusRule | null
  onClose: () => void
}) {
  return open ? <RuleForm key={rule?.id ?? 'new'} rule={rule} onClose={onClose} /> : null
}

function trimQty(value: string): string {
  return formatQuantity(value).replace(',', '.')
}

function RuleForm({ rule, onClose }: { rule: BonusRule | null; onClose: () => void }) {
  const { t } = useTranslation()
  const save = useSaveBonusRule()
  const locked = (rule?.applications_count ?? 0) > 0
  const [scope, setScope] = useState<'all' | 'product' | 'category'>(
    rule?.product ? 'product' : rule?.category ? 'category' : 'all',
  )
  const categories = useCategories()
  const [categoryId, setCategoryId] = useState(rule?.category?.id ?? '')
  const [product, setProduct] = useState<ProductSearchResult | null>(
    rule?.product ? { ...rule.product, stock: '0', price: '0' } : null,
  )
  const [buy, setBuy] = useState(rule ? trimQty(rule.buy_qty) : '')
  const [bonus, setBonus] = useState(rule ? trimQty(rule.bonus_qty) : '')
  const [repeatable, setRepeatable] = useState(rule?.is_repeatable ?? true)
  const [limited, setLimited] = useState(rule ? rule.budget_total !== null : false)
  const [budget, setBudget] = useState(rule?.budget_total ? trimQty(rule.budget_total) : '')
  const [startsAt, setStartsAt] = useState(toLocalInput(rule?.starts_at))
  const [endsAt, setEndsAt] = useState(toLocalInput(rule?.ends_at))
  const [active, setActive] = useState(rule?.is_active ?? true)
  const [errors, setErrors] = useState<Partial<Record<Field, string>>>({})
  const [formError, setFormError] = useState<string | null>(null)

  // Global rules count in whole pieces; a product rule follows the product's unit.
  const unit: Unit = scope === 'product' && product ? product.unit : 'dona'
  const buyQty = parseQuantityInput(buy, unit)
  const bonusQty = parseQuantityInput(bonus, unit)
  const budgetQty = limited ? parseQuantityInput(budget, unit) : null

  const preview =
    buyQty && bonusQty
      ? (() => {
          const tier = { buy: toMilli(buyQty), bonus: toMilli(bonusQty), repeatable }
          const sample = fromMilli(tier.buy * 2 + Math.floor(tier.buy / 2))
          return {
            sentence: t(repeatable ? 'bonuses.sentence_repeat' : 'bonuses.sentence_once', {
              buy: formatQuantity(buyQty, unit),
              bonus: formatQuantity(bonusQty, unit),
            }),
            example: t('bonuses.example', {
              quantity: formatQuantity(sample, unit),
              bonus: formatQuantity(fromMilli(exampleBonus(sample, [tier])), unit),
            }),
          }
        })()
      : null

  function validate(): BonusRuleInput | null {
    const next: Partial<Record<Field, string>> = {}
    if (scope === 'product' && !product) next.product_id = t('bonuses.v_product')
    if (scope === 'category' && !categoryId) next.category_id = t('bonuses.v_category')
    if (!buyQty) next.buy_qty = t('bonuses.v_quantity')
    if (!bonusQty) next.bonus_qty = t('bonuses.v_quantity')
    if (limited && !budgetQty) next.budget_total = t('bonuses.v_quantity')
    const starts = fromLocalInput(startsAt)
    const ends = fromLocalInput(endsAt)
    if (starts && ends && starts >= ends) next.ends_at = t('bonuses.v_window')
    setErrors(next)
    if (Object.keys(next).length > 0 || !buyQty || !bonusQty) return null
    return {
      product_id: scope === 'product' ? (product?.id ?? null) : null,
      category_id: scope === 'category' ? categoryId : null,
      buy_qty: buyQty,
      bonus_qty: bonusQty,
      is_repeatable: repeatable,
      budget_total: budgetQty,
      starts_at: starts,
      ends_at: ends,
      is_active: active,
    }
  }

  async function submit() {
    const input = validate()
    if (!input) return
    setFormError(null)
    try {
      await save.mutateAsync({ id: rule?.id ?? null, input })
      onClose()
    } catch (error) {
      const apiError = toApiError(error)
      const fieldErrors: Partial<Record<Field, string>> = {}
      const other: string[] = []
      for (const [name, messages] of Object.entries(apiError.fields)) {
        if ((FIELDS as readonly string[]).includes(name)) fieldErrors[name as Field] = messages.join(' ')
        else other.push(...messages)
      }
      setErrors(fieldErrors)
      if (apiError.status === 404) setFormError(t('bonuses.product_missing'))
      else if (other.length > 0) setFormError(other.join(' '))
      else if (Object.keys(fieldErrors).length === 0)
        setFormError(errorMessage(apiError.code, apiError.message))
    }
  }

  return (
    <Modal
      open
      size="lg"
      title={rule ? t('bonuses.edit_title') : t('bonuses.create_title')}
      onClose={onClose}
      dismissible={!save.isPending}
      footer={
        <>
          <Button variant="secondary" onClick={onClose} disabled={save.isPending}>
            {t('common.cancel')}
          </Button>
          <Button type="submit" form="bonus-rule-form" loading={save.isPending}>
            {t('common.save')}
          </Button>
        </>
      }
    >
      <form
        id="bonus-rule-form"
        className="flex flex-col gap-4"
        noValidate
        onSubmit={(event) => {
          event.preventDefault()
          void submit()
        }}
      >
        {formError && <Alert tone="error">{formError}</Alert>}
        {locked && <Alert tone="info">{t('bonuses.locked_hint')}</Alert>}

        <div className="flex flex-col gap-1.5">
          <span className="text-xs font-medium text-muted">{t('bonuses.scope')}</span>
          <div className={locked ? 'pointer-events-none opacity-60' : undefined}>
            <Segmented
              label={t('bonuses.scope')}
              value={scope}
              onChange={(value) => {
                setScope(value)
                setErrors({})
              }}
              options={[
                { value: 'all', label: t('bonuses.scope_all') },
                { value: 'category', label: t('bonuses.scope_category') },
                { value: 'product', label: t('bonuses.scope_product') },
              ]}
            />
          </div>
          <p className="text-xs text-faint">{t(`bonuses.scope_${scope}_hint`)}</p>
        </div>

        {scope === 'category' && (
          <Select
            label={t('bonuses.category')}
            placeholder={t('bonuses.choose_category')}
            options={(categories.data ?? []).map((item) => ({ value: item.id, label: item.name }))}
            value={categoryId}
            disabled={locked}
            onChange={(event) => setCategoryId(event.target.value)}
            error={
              errors.category_id ??
              (categories.data?.length === 0 ? t('bonuses.no_categories_yet') : undefined)
            }
          />
        )}

        {scope === 'product' &&
          (locked && product ? (
            <Input label={t('bonuses.product')} value={`${product.code} ${product.name}`} disabled readOnly />
          ) : (
            <ProductCombobox
              label={t('bonuses.product')}
              selected={product}
              onSelect={setProduct}
              error={errors.product_id}
            />
          ))}

        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
          <Input
            label={t('bonuses.buy_qty')}
            inputMode="decimal"
            value={buy}
            onChange={(event) => setBuy(event.target.value)}
            error={errors.buy_qty}
            disabled={locked}
            placeholder="10"
          />
          <Input
            label={t('bonuses.bonus_qty')}
            inputMode="decimal"
            value={bonus}
            onChange={(event) => setBonus(event.target.value)}
            error={errors.bonus_qty}
            disabled={locked}
            placeholder="1"
          />
        </div>

        <label className="flex items-start gap-2 text-sm">
          <input
            type="checkbox"
            className="mt-0.5 size-4"
            checked={repeatable}
            disabled={locked}
            onChange={(event) => setRepeatable(event.target.checked)}
          />
          <span>
            {t('bonuses.repeatable')}
            <span className="block text-xs text-faint">{t('bonuses.repeatable_hint')}</span>
          </span>
        </label>

        {preview && (
          <div className="rounded-xl border border-emerald-500/25 bg-emerald-500/8 px-4 py-3 text-sm">
            <p className="font-medium">{preview.sentence}</p>
            <p className="mt-0.5 text-xs text-muted">{preview.example}</p>
          </div>
        )}

        <div className="flex flex-col gap-2">
          <label className="flex items-center gap-2 text-sm">
            <input
              type="checkbox"
              className="size-4"
              checked={limited}
              onChange={(event) => setLimited(event.target.checked)}
            />
            {t('bonuses.limit_budget')}
          </label>
          {limited ? (
            <Input
              label={t('bonuses.budget_total')}
              inputMode="decimal"
              value={budget}
              onChange={(event) => setBudget(event.target.value)}
              error={errors.budget_total}
              hint={
                rule && rule.budget_total !== null
                  ? t('bonuses.budget_used_hint', { value: formatQuantity(rule.budget_used, unit) })
                  : t('bonuses.budget_hint')
              }
            />
          ) : (
            errors.budget_total && <p className="text-xs text-red-500">{errors.budget_total}</p>
          )}
        </div>

        <div className="grid grid-cols-1 gap-4 sm:grid-cols-2">
          <Input
            type="datetime-local"
            label={t('bonuses.starts_at')}
            value={startsAt}
            onChange={(event) => setStartsAt(event.target.value)}
            error={errors.starts_at}
          />
          <Input
            type="datetime-local"
            label={t('bonuses.ends_at')}
            value={endsAt}
            onChange={(event) => setEndsAt(event.target.value)}
            error={errors.ends_at}
          />
        </div>

        <label className="flex items-center gap-2 text-sm">
          <input
            type="checkbox"
            className="size-4"
            checked={active}
            onChange={(event) => setActive(event.target.checked)}
          />
          {t('bonuses.is_active')}
        </label>
        {errors.is_active && <p className="-mt-2 text-xs text-red-500">{errors.is_active}</p>}
      </form>
    </Modal>
  )
}

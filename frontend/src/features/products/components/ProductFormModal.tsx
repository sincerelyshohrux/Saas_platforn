import { zodResolver } from '@hookform/resolvers/zod'
import { useRef, useState } from 'react'
import { useForm, useWatch } from 'react-hook-form'
import { useTranslation } from 'react-i18next'

import { applyFieldErrors, toApiError } from '@/shared/api/errors'
import { errorMessage } from '@/shared/i18n'
import { Alert } from '@/shared/ui/Alert'
import { Button } from '@/shared/ui/Button'
import { Input } from '@/shared/ui/Input'
import { Modal } from '@/shared/ui/Modal'
import { Select } from '@/shared/ui/Select'
import { compareMoney, parseMoneyInput } from '@/shared/utils/money'
import { UNITS } from '@/shared/utils/quantity'

import { useCategories, useCreateProduct, useProductImage, useUpdateProduct } from '../hooks'
import { formDefaults, productSchema, toProductInput, type ProductForm } from '../productSchema'
import type { Product } from '../types'

const FIELDS = [
  'code',
  'name',
  'price',
  'cost_price',
  'unit',
  'min_stock',
  'category_id',
  'weight_kg',
  'exclude_from_global_bonus',
  'is_active',
] as const
const IMAGE_TYPES = ['image/jpeg', 'image/png', 'image/webp']
const IMAGE_MAX_BYTES = 5 * 1024 * 1024

/** mode "create": product = null. The image section appears once the product exists. */
export function ProductFormModal({
  open,
  product,
  onClose,
}: {
  open: boolean
  product: Product | null
  onClose: () => void
}) {
  return open ? <ProductFormBody key={product?.id ?? 'new'} product={product} onClose={onClose} /> : null
}

function ProductFormBody({ product, onClose }: { product: Product | null; onClose: () => void }) {
  const { t } = useTranslation()
  const create = useCreateProduct()
  const update = useUpdateProduct()
  const pending = create.isPending || update.isPending
  const categories = useCategories()
  const [formError, setFormError] = useState<string | null>(null)

  const {
    register,
    handleSubmit,
    setError,
    control,
    formState: { errors },
  } = useForm<ProductForm>({ resolver: zodResolver(productSchema()), defaultValues: formDefaults(product) })

  // Not blocking (some goods really are free), but a missing cost makes every sale look like pure profit.
  const costText = useWatch({ control, name: 'cost_price' })
  const costValue = costText?.trim() ? parseMoneyInput(costText) : '0.00'
  const costMissing = costValue !== null && compareMoney(costValue, '0') === 0

  const onSubmit = handleSubmit(async (values) => {
    setFormError(null)
    try {
      const input = toProductInput(values)
      if (product) await update.mutateAsync({ id: product.id, input })
      else await create.mutateAsync(input)
      onClose()
    } catch (error) {
      const apiError = toApiError(error)
      const unmatched = applyFieldErrors(apiError, setError, FIELDS)
      if (apiError.code !== 'validation_error' || unmatched.length) {
        setFormError(unmatched[0] ?? errorMessage(apiError.code, apiError.message))
      }
    }
  })

  return (
    <Modal
      open
      title={product ? t('products.edit_title') : t('products.create_title')}
      onClose={onClose}
      size="lg"
      dismissible={!pending}
      footer={
        <>
          <Button variant="secondary" onClick={onClose} disabled={pending}>
            {t('common.cancel')}
          </Button>
          <Button type="submit" form="product-form" loading={pending}>
            {t('common.save')}
          </Button>
        </>
      }
    >
      <form id="product-form" className="flex flex-col gap-4" onSubmit={(e) => void onSubmit(e)} noValidate>
        {formError && <Alert tone="error">{formError}</Alert>}
        <div className="grid gap-4 sm:grid-cols-[1fr_2fr]">
          <Input
            label={t('products.code')}
            autoCapitalize="none"
            spellCheck={false}
            error={errors.code?.message}
            {...register('code')}
          />
          <Input label={t('products.name')} error={errors.name?.message} {...register('name')} />
        </div>
        <div className="grid gap-4 sm:grid-cols-3">
          <Input
            label={t('products.price')}
            inputMode="decimal"
            placeholder="12 500"
            error={errors.price?.message}
            {...register('price')}
          />
          <Input
            label={t('products.cost_price')}
            inputMode="decimal"
            placeholder="0"
            error={errors.cost_price?.message}
            {...register('cost_price')}
          />
          <Select
            label={t('products.unit')}
            options={UNITS.map((unit) => ({ value: unit, label: t(`units.${unit}`) }))}
            error={errors.unit?.message}
            {...register('unit')}
          />
        </div>
        {costMissing && (
          <div data-testid="cost-warning">
            <Alert tone="warning">{t('products.cost_missing')}</Alert>
          </div>
        )}
        <div className="grid gap-4 sm:grid-cols-2">
          <Select
            label={t('products.category')}
            placeholder={t('products.no_category')}
            options={(categories.data ?? []).map((category) => ({
              value: category.id,
              label: category.name,
            }))}
            error={errors.category_id?.message}
            {...register('category_id')}
          />
          <label className="flex items-start gap-2 self-center pt-5 text-sm">
            <input type="checkbox" className="mt-0.5 size-4" {...register('exclude_from_global_bonus')} />
            <span>
              {t('products.exclude_global_bonus')}
              <span className="block text-xs text-faint">{t('products.exclude_global_bonus_hint')}</span>
            </span>
          </label>
        </div>
        <div className="grid gap-4 sm:grid-cols-2">
          <Input
            label={t('products.weight_kg')}
            hint={t('products.weight_hint')}
            inputMode="decimal"
            placeholder="0,5"
            error={errors.weight_kg?.message}
            {...register('weight_kg')}
          />
          <Input
            label={t('products.min_stock')}
            hint={t('products.min_stock_hint')}
            inputMode="decimal"
            placeholder="0"
            error={errors.min_stock?.message}
            {...register('min_stock')}
          />
          {product && (
            <label className="flex items-center gap-2 self-center pt-5 text-sm">
              <input type="checkbox" className="size-4" {...register('is_active')} />
              {t('products.is_active')}
            </label>
          )}
        </div>
      </form>
      {product && <ImageSection product={product} />}
    </Modal>
  )
}

function ImageSection({ product }: { product: Product }) {
  const { t } = useTranslation()
  const mutation = useProductImage()
  const inputRef = useRef<HTMLInputElement>(null)
  const [preview, setPreview] = useState(product.image_url)
  const [error, setError] = useState<string | null>(null)

  async function change(file: File | null) {
    setError(null)
    if (file && (!IMAGE_TYPES.includes(file.type) || file.size > IMAGE_MAX_BYTES)) {
      setError(t('products.image_invalid'))
      return
    }
    try {
      const updated = await mutation.mutateAsync({ id: product.id, file })
      setPreview(updated.image_url)
    } catch (err) {
      const apiError = toApiError(err)
      setError(apiError.fields.image?.[0] ?? errorMessage(apiError.code, apiError.message))
    }
  }

  return (
    <section className="mt-6 border-t border-line pt-4 ">
      <h3 className="mb-3 text-sm font-semibold">{t('products.image')}</h3>
      {error && (
        <div className="mb-3">
          <Alert tone="error">{error}</Alert>
        </div>
      )}
      <div className="flex flex-wrap items-center gap-4">
        <div className="flex size-24 items-center justify-center overflow-hidden rounded-xl border border-line bg-subtle">
          {preview ? (
            <img src={preview} alt={product.name} className="size-full object-cover" />
          ) : (
            <span className="text-xl font-semibold text-faint">{product.code.slice(0, 2)}</span>
          )}
        </div>
        <div className="flex flex-wrap gap-2">
          <input
            ref={inputRef}
            type="file"
            accept={IMAGE_TYPES.join(',')}
            className="hidden"
            onChange={(event) => {
              void change(event.target.files?.[0] ?? null)
              event.target.value = ''
            }}
          />
          <Button
            variant="secondary"
            size="sm"
            loading={mutation.isPending}
            onClick={() => inputRef.current?.click()}
          >
            {preview ? t('products.image_replace') : t('products.image_upload')}
          </Button>
          {preview && (
            <Button variant="ghost" size="sm" disabled={mutation.isPending} onClick={() => void change(null)}>
              {t('products.image_delete')}
            </Button>
          )}
        </div>
        <p className="w-full text-xs text-muted">{t('products.image_hint')}</p>
      </div>
    </section>
  )
}

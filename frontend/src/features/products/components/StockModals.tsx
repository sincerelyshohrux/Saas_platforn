import { useRef, useState } from 'react'
import { useTranslation } from 'react-i18next'

import { toApiError, type ApiError } from '@/shared/api/errors'
import { useIdempotencyKey } from '@/shared/hooks/useIdempotencyKey'
import { errorMessage } from '@/shared/i18n'
import { Alert } from '@/shared/ui/Alert'
import { Button } from '@/shared/ui/Button'
import { cn } from '@/shared/ui/cn'
import { Input } from '@/shared/ui/Input'
import { Modal } from '@/shared/ui/Modal'
import { formatQuantity, parseQuantityInput } from '@/shared/utils/quantity'

import { useAddStock, useAdjustStock } from '../hooks'
import type { Product, ProductSearchResult } from '../types'
import { ProductCombobox } from './ProductCombobox'

function describeError(error: ApiError): string {
  if (error.code === 'insufficient_stock') return [error.message, ...(error.fields.items ?? [])].join(' ')
  return Object.values(error.fields).flat()[0] ?? errorMessage(error.code, error.message)
}

function asSearchResult(product: Product): ProductSearchResult {
  const { id, code, name, unit, stock, price } = product
  return { id, code, name, unit, stock, price }
}

/* ---------------------------------------------------------------- add stock */

export function AddStockModal({
  open,
  initialProduct,
  onClose,
}: {
  open: boolean
  initialProduct: Product | null
  onClose: () => void
}) {
  return open ? (
    <AddStockForm key={initialProduct?.id ?? 'new'} initialProduct={initialProduct} onClose={onClose} />
  ) : null
}

function AddStockForm({ initialProduct, onClose }: { initialProduct: Product | null; onClose: () => void }) {
  const { t } = useTranslation()
  const mutation = useAddStock()
  const [key, renewKey] = useIdempotencyKey()
  const comboRef = useRef<HTMLInputElement>(null)
  const quantityRef = useRef<HTMLInputElement>(null)
  const [product, setProduct] = useState<ProductSearchResult | null>(
    initialProduct ? asSearchResult(initialProduct) : null,
  )
  const [quantity, setQuantity] = useState('')
  const [note, setNote] = useState('')
  const [errors, setErrors] = useState<{ product?: string; quantity?: string; form?: string }>({})
  const [last, setLast] = useState<string | null>(null)
  const [comboVersion, setComboVersion] = useState(0)

  async function submit() {
    const next: typeof errors = {}
    if (!product) next.product = t('products.v_product')
    const parsed = product ? parseQuantityInput(quantity, product.unit) : null
    if (product && parsed === null) next.quantity = t('products.v_quantity')
    setErrors(next)
    if (!product || parsed === null) return
    try {
      const result = await mutation.mutateAsync({
        input: { product_id: product.id, quantity: parsed, note: note.trim() || undefined },
        key,
      })
      renewKey()
      setLast(
        t('products.stock_added', {
          product: `${product.code} ${product.name}`,
          quantity: formatQuantity(parsed, product.unit),
          stock: formatQuantity(result.stock, product.unit),
        }),
      )
      // Ready for the next product: keyboard-only flow.
      setProduct(null)
      setQuantity('')
      setNote('')
      setComboVersion((v) => v + 1)
      setTimeout(() => comboRef.current?.focus(), 0)
    } catch (error) {
      setErrors({ form: describeError(toApiError(error)) })
    }
  }

  return (
    <Modal
      open
      title={t('products.add_stock_title')}
      onClose={onClose}
      dismissible={!mutation.isPending}
      footer={
        <>
          <Button variant="secondary" onClick={onClose} disabled={mutation.isPending}>
            {t('common.close')}
          </Button>
          <Button type="submit" form="add-stock-form" loading={mutation.isPending}>
            {t('products.add_stock_submit')}
          </Button>
        </>
      }
    >
      <form
        id="add-stock-form"
        className="flex flex-col gap-4"
        noValidate
        onSubmit={(event) => {
          event.preventDefault()
          void submit()
        }}
      >
        {last && <Alert tone="success">{last}</Alert>}
        {errors.form && <Alert tone="error">{errors.form}</Alert>}
        <ProductCombobox
          key={comboVersion}
          ref={comboRef}
          label={t('products.product')}
          selected={product}
          onSelect={(value) => {
            setProduct(value)
            if (value) setTimeout(() => quantityRef.current?.focus(), 0)
          }}
          error={errors.product}
          autoFocus={!initialProduct}
        />
        {product && (
          <p className="-mt-2 text-xs text-muted">
            {t('products.current_stock')}: {formatQuantity(product.stock, product.unit)}
          </p>
        )}
        <Input
          ref={quantityRef}
          label={product ? `${t('products.quantity')} (${product.unit})` : t('products.quantity')}
          inputMode="decimal"
          value={quantity}
          onChange={(event) => setQuantity(event.target.value)}
          error={errors.quantity}
          autoFocus={Boolean(initialProduct)}
        />
        <Input
          label={`${t('products.note')} (${t('common.optional')})`}
          value={note}
          maxLength={300}
          onChange={(event) => setNote(event.target.value)}
        />
      </form>
    </Modal>
  )
}

/* ------------------------------------------------------------- adjust stock */

export function AdjustStockModal({ product, onClose }: { product: Product | null; onClose: () => void }) {
  return product ? <AdjustStockForm key={product.id} product={product} onClose={onClose} /> : null
}

function AdjustStockForm({ product, onClose }: { product: Product; onClose: () => void }) {
  const { t } = useTranslation()
  const mutation = useAdjustStock()
  const [key] = useIdempotencyKey()
  const [direction, setDirection] = useState<'plus' | 'minus'>('minus')
  const [quantity, setQuantity] = useState('')
  const [reason, setReason] = useState('')
  const [errors, setErrors] = useState<{ quantity?: string; reason?: string; form?: string }>({})

  async function submit() {
    const parsed = parseQuantityInput(quantity, product.unit)
    const next: typeof errors = {}
    if (parsed === null) next.quantity = t('products.v_quantity')
    if (reason.trim().length < 3) next.reason = t('products.v_reason')
    setErrors(next)
    if (parsed === null || next.reason) return
    try {
      await mutation.mutateAsync({
        input: {
          product_id: product.id,
          quantity: direction === 'minus' ? `-${parsed}` : parsed,
          reason: reason.trim(),
        },
        key,
      })
      onClose()
    } catch (error) {
      setErrors({ form: describeError(toApiError(error)) })
    }
  }

  return (
    <Modal
      open
      title={`${t('products.adjust_title')}: ${product.code}`}
      onClose={onClose}
      dismissible={!mutation.isPending}
      footer={
        <>
          <Button variant="secondary" onClick={onClose} disabled={mutation.isPending}>
            {t('common.cancel')}
          </Button>
          <Button type="submit" form="adjust-stock-form" loading={mutation.isPending}>
            {t('common.save')}
          </Button>
        </>
      }
    >
      <form
        id="adjust-stock-form"
        className="flex flex-col gap-4"
        noValidate
        onSubmit={(event) => {
          event.preventDefault()
          void submit()
        }}
      >
        {errors.form && <Alert tone="error">{errors.form}</Alert>}
        <p className="text-sm">
          <span className="font-medium">{product.name}</span> · {t('products.current_stock')}:{' '}
          {formatQuantity(product.stock, product.unit)}
        </p>
        <div className="grid grid-cols-2 gap-2" role="radiogroup" aria-label={t('products.adjust_direction')}>
          {(['minus', 'plus'] as const).map((value) => (
            <button
              key={value}
              type="button"
              role="radio"
              aria-checked={direction === value}
              onClick={() => setDirection(value)}
              className={cn(
                'h-10 rounded-lg border text-sm font-medium',
                direction === value
                  ? value === 'minus'
                    ? 'border-red-500 bg-red-50 text-red-700 dark:bg-red-950/40 dark:text-red-300'
                    : 'border-emerald-500 bg-emerald-50 text-emerald-700 dark:bg-emerald-950/40 dark:text-emerald-300'
                  : 'border-line',
              )}
            >
              {t(`products.adjust_${value}`)}
            </button>
          ))}
        </div>
        <Input
          label={`${t('products.quantity')} (${product.unit})`}
          inputMode="decimal"
          autoFocus
          value={quantity}
          onChange={(event) => setQuantity(event.target.value)}
          error={errors.quantity}
        />
        <Input
          label={t('products.reason')}
          placeholder={t('products.reason_placeholder')}
          value={reason}
          maxLength={300}
          onChange={(event) => setReason(event.target.value)}
          error={errors.reason}
        />
      </form>
    </Modal>
  )
}

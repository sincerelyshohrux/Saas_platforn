import { z } from 'zod'

import i18n from '@/shared/i18n'
import { parseMoneyInput } from '@/shared/utils/money'
import { isFractionalUnit, UNITS, type Unit } from '@/shared/utils/quantity'

import type { Product, ProductInput } from './types'

const money = (message: string) =>
  z
    .string()
    .trim()
    .refine((value) => parseMoneyInput(value) !== null, message)

/** Mirrors backend apps/catalog/text_rules.py. */
export const NAME_RE = /^[\p{L}\p{N}_\s\-'ʻʼ‘’.,/()%+"№#&:×*]+$/u
export const CODE_RE = /^[\p{L}\p{N}_\-./]+$/u

export function productSchema() {
  return z
    .object({
      code: z
        .string()
        .trim()
        .min(1, i18n.t('products.v_code'))
        .max(64)
        .regex(CODE_RE, i18n.t('products.v_code_chars')),
      name: z
        .string()
        .trim()
        .min(1, i18n.t('products.v_name'))
        .max(255)
        .regex(NAME_RE, i18n.t('products.v_name_chars')),
      price: money(i18n.t('products.v_price')),
      cost_price: z
        .string()
        .trim()
        .refine((value) => value === '' || parseMoneyInput(value) !== null, i18n.t('products.v_price')),
      unit: z.enum(UNITS),
      min_stock: z.string().trim(),
      category_id: z.string(),
      weight_kg: z
        .string()
        .trim()
        .refine(
          (value) => value === '' || /^\d{1,6}([.,]\d{1,3})?$/.test(value),
          i18n.t('products.v_weight'),
        ),
      exclude_from_global_bonus: z.boolean(),
      is_active: z.boolean(),
    })
    .superRefine((values, ctx) => {
      if (values.min_stock !== '' && !minStockValid(values.min_stock, values.unit)) {
        ctx.addIssue({ code: 'custom', path: ['min_stock'], message: i18n.t('products.v_min_stock') })
      }
    })
}

function minStockValid(value: string, unit: Unit): boolean {
  const text = value.replace(',', '.')
  return isFractionalUnit(unit) ? /^\d+(\.\d{1,3})?$/.test(text) : /^\d+$/.test(text)
}

export type ProductForm = z.infer<ReturnType<typeof productSchema>>

export function toProductInput(form: ProductForm): ProductInput {
  return {
    code: form.code,
    name: form.name,
    price: parseMoneyInput(form.price) ?? '0.00',
    cost_price: parseMoneyInput(form.cost_price || '0') ?? '0.00',
    unit: form.unit,
    min_stock: form.min_stock ? form.min_stock.replace(',', '.') : '0',
    category_id: form.category_id || null,
    weight_kg: form.weight_kg ? form.weight_kg.replace(',', '.') : null,
    exclude_from_global_bonus: form.exclude_from_global_bonus,
    is_active: form.is_active,
  }
}

/** API decimal string → editable text ("12500.00" → "12500", "3000.50" → "3000,50"). */
function editableMoney(value: string | undefined): string {
  if (!value) return ''
  return value.endsWith('.00') ? value.slice(0, -3) : value.replace('.', ',')
}

function editableQuantity(value: string): string {
  const trimmed = value.replace(/\.?0+$/, '')
  return trimmed === '0' ? '' : trimmed
}

export function formDefaults(product: Product | null): ProductForm {
  return {
    code: product?.code ?? '',
    name: product?.name ?? '',
    price: editableMoney(product?.price),
    cost_price: editableMoney(product?.cost_price),
    unit: product?.unit ?? 'dona',
    min_stock: product ? editableQuantity(product.min_stock) : '',
    category_id: product?.category?.id ?? '',
    weight_kg: product?.weight_kg ? product.weight_kg.replace(/\.?0+$/, '') : '',
    exclude_from_global_bonus: product?.exclude_from_global_bonus ?? false,
    is_active: product?.is_active ?? true,
  }
}

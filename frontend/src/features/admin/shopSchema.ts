import { z } from 'zod'

import i18n from '@/shared/i18n'
import { normalizePhone } from '@/shared/utils/phone'

import { REGIONS, type ShopCreateInput, type ShopFields } from './types'

const COORD_RE = /^-?\d{1,3}(?:\.\d{1,6})?$/

function coordinate(max: number, message: string) {
  return z
    .string()
    .trim()
    .refine((value) => value === '' || (COORD_RE.test(value) && Math.abs(Number(value)) <= max), message)
}

function baseShape() {
  return {
    name: z.string().trim().min(2, i18n.t('shops.v_name')).max(200),
    phone: z
      .string()
      .trim()
      .refine((value) => value === '' || normalizePhone(value) !== null, i18n.t('shops.v_phone')),
    region: z.union([z.enum(REGIONS), z.literal('')]),
    address: z.string().trim().max(300),
    latitude: coordinate(90, i18n.t('shops.v_latitude')),
    longitude: coordinate(180, i18n.t('shops.v_longitude')),
  }
}

function coordsPair<T extends { latitude: string; longitude: string }>(values: T, ctx: z.RefinementCtx) {
  if ((values.latitude === '') !== (values.longitude === '')) {
    ctx.addIssue({
      code: 'custom',
      path: [values.latitude === '' ? 'latitude' : 'longitude'],
      message: i18n.t('shops.v_coords_pair'),
    })
  }
}

export function shopCreateSchema() {
  return z
    .object({
      ...baseShape(),
      slug: z
        .string()
        .trim()
        .regex(/^[a-z0-9][a-z0-9-]{1,38}[a-z0-9]$/, i18n.t('shops.v_slug')),
      username: z
        .string()
        .trim()
        .regex(/^[A-Za-z0-9_.-]{3,150}$/, i18n.t('shops.v_username')),
      full_name: z.string().trim().max(150),
    })
    .superRefine(coordsPair)
}

export function shopEditSchema() {
  return z.object(baseShape()).superRefine(coordsPair)
}

export type ShopCreateForm = z.infer<ReturnType<typeof shopCreateSchema>>
export type ShopEditForm = z.infer<ReturnType<typeof shopEditSchema>>

/** Form strings → API payload (normalized phone, nulls for empty coordinates). */
export function toShopFields(form: ShopEditForm): ShopFields {
  return {
    name: form.name,
    phone: form.phone ? (normalizePhone(form.phone) ?? form.phone) : '',
    region: form.region,
    address: form.address,
    latitude: form.latitude || null,
    longitude: form.longitude || null,
  }
}

export function toShopCreateInput(form: ShopCreateForm): ShopCreateInput {
  return { ...toShopFields(form), slug: form.slug, username: form.username, full_name: form.full_name }
}

/** Suggest a slug from the shop name: "Baraka Savdo" → "baraka-savdo". */
export function slugify(name: string): string {
  return name
    .toLowerCase()
    .replace(/[ʻʼ‘’'`]/g, '')
    .replace(/[^a-z0-9]+/g, '-')
    .replace(/^-+|-+$/g, '')
    .slice(0, 40)
    .replace(/-+$/g, '')
}

import { describe, expect, it } from 'vitest'

import { formDefaults, productSchema, toProductInput } from './productSchema'
import type { Product } from './types'

const base = {
  code: 'A1',
  name: 'Daftar',
  price: '12 500',
  cost_price: '',
  unit: 'dona' as const,
  min_stock: '',
  category_id: '',
  weight_kg: '',
  exclude_from_global_bonus: false,
  is_active: true,
}

describe('productSchema', () => {
  it('normalizes money to API strings', () => {
    const input = toProductInput(productSchema().parse(base))
    expect(input).toMatchObject({
      price: '12500.00',
      cost_price: '0.00',
      min_stock: '0',
      category_id: null,
      exclude_from_global_bonus: false,
    })
    expect(toProductInput(productSchema().parse({ ...base, category_id: 'c1' })).category_id).toBe('c1')
  })

  it.each([
    [{ price: 'abc' }, 'price'],
    [{ price: '' }, 'price'],
    [{ cost_price: '1.2345' }, 'cost_price'],
    [{ code: '' }, 'code'],
    [{ min_stock: '2.5' }, 'min_stock'],
    [{ name: 'Sovun 😀' }, 'name'],
    [{ name: 'Daftar <b>' }, 'name'],
    [{ code: 'A 1' }, 'code'],
    [{ code: 'A#1' }, 'code'],
  ])('rejects %o', (patch, field) => {
    const result = productSchema().safeParse({ ...base, ...patch })
    expect(result.success).toBe(false)
    expect(result.error?.issues.map((issue) => issue.path[0])).toContain(field)
  })

  it.each(['Sovun_Ariel-3', 'Oʻzbek gʻalla 1.5 kg (qora)', 'Ruchka №5, 50%', 'Тетрадь 12'])(
    'accepts the name %s',
    (name) => {
      expect(productSchema().safeParse({ ...base, name, code: 'A-1_x.2/3' }).success).toBe(true)
    },
  )

  it('keeps tiyin in prices', () => {
    expect(toProductInput(productSchema().parse({ ...base, price: '12 500,55' })).price).toBe('12500.55')
  })

  it('allows fractional min stock for kg', () => {
    const input = toProductInput(productSchema().parse({ ...base, unit: 'kg', min_stock: '2,5' }))
    expect(input.min_stock).toBe('2.5')
  })
})

describe('formDefaults', () => {
  it('turns API strings into editable text', () => {
    const product = {
      code: 'A1',
      name: 'X',
      price: '12500.00',
      cost_price: '3000.50',
      unit: 'kg',
      min_stock: '2.500',
      is_active: true,
    } as Product
    expect(formDefaults(product)).toMatchObject({ price: '12500', cost_price: '3000,50', min_stock: '2.5' })
  })
})

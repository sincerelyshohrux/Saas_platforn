import { describe, expect, it } from 'vitest'

import { shopCreateSchema, slugify, toShopCreateInput } from './shopSchema'

const valid = {
  name: 'Baraka Savdo',
  slug: 'baraka-savdo',
  username: 'baraka_admin',
  full_name: '',
  phone: '90 123 45 67',
  region: 'samarkand' as const,
  address: '',
  latitude: '39.654722',
  longitude: '66.975833',
}

describe('shopCreateSchema', () => {
  it('accepts a valid form and normalizes the payload', () => {
    const parsed = shopCreateSchema().parse(valid)
    expect(toShopCreateInput(parsed)).toMatchObject({
      phone: '+998901234567',
      latitude: '39.654722',
      slug: 'baraka-savdo',
    })
  })

  it.each([
    [{ slug: 'Bad Slug' }, 'slug'],
    [{ slug: '-ab' }, 'slug'],
    [{ username: 'a b' }, 'username'],
    [{ phone: '123' }, 'phone'],
    [{ latitude: '95' }, 'latitude'],
    [{ longitude: '' }, 'longitude'],
    [{ name: 'A' }, 'name'],
  ])('rejects %o on %s', (patch, field) => {
    const result = shopCreateSchema().safeParse({ ...valid, ...patch })
    expect(result.success).toBe(false)
    expect(result.error?.issues.map((issue) => issue.path[0])).toContain(field)
  })

  it('allows empty optional fields', () => {
    const parsed = shopCreateSchema().parse({ ...valid, phone: '', region: '', latitude: '', longitude: '' })
    expect(toShopCreateInput(parsed)).toMatchObject({ phone: '', latitude: null, longitude: null })
  })
})

describe('slugify', () => {
  it.each([
    ['Baraka Savdo', 'baraka-savdo'],
    ["O'zbek Do'kon №1", 'ozbek-dokon-1'],
    ['  --Hello--  ', 'hello'],
  ])('%s → %s', (input, expected) => {
    expect(slugify(input)).toBe(expected)
  })
})

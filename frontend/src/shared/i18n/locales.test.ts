import { describe, expect, it } from 'vitest'

import en from './en.json'
import ru from './ru.json'
import uz from './uz.json'

type Tree = { [key: string]: string | Tree }

function flatten(tree: Tree, prefix = ''): Record<string, string> {
  return Object.entries(tree).reduce<Record<string, string>>((acc, [key, value]) => {
    const path = prefix ? `${prefix}.${key}` : key
    return typeof value === 'string' ? { ...acc, [path]: value } : { ...acc, ...flatten(value, path) }
  }, {})
}

const placeholders = (text: string) => [...text.matchAll(/{{\s*(\w+)\s*}}/g)].map((m) => m[1]).sort()

describe('locales', () => {
  const base = flatten(uz as Tree)
  it.each([
    ['ru', ru],
    ['en', en],
  ])('%s has exactly the Uzbek keys and placeholders', (_name, locale) => {
    const other = flatten(locale as Tree)
    expect(Object.keys(other).sort()).toEqual(Object.keys(base).sort())
    for (const [key, text] of Object.entries(base)) {
      expect(placeholders(other[key] ?? ''), key).toEqual(placeholders(text))
      expect((other[key] ?? '').trim(), key).not.toBe('')
    }
  })
})

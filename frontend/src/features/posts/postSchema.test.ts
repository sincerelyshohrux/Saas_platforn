import { describe, expect, it } from 'vitest'

import {
  canApprove,
  canCancel,
  canDelete,
  canEdit,
  defaultPublishAt,
  formatBytes,
  fromLocalInput,
  hashtagCount,
  parsePostJson,
  postSchema,
  STATUS_TONE,
  toFormData,
  toLocalInput,
} from './postSchema'
import { POST_STATUSES } from './types'

const NOW = new Date('2026-11-26T10:00:00Z') // 15:00 in Tashkent
const MB = 1024 * 1024
const schema = postSchema(10 * MB, () => NOW)

const mp4 = (size = 100, name = 'reel.mp4') => new File([new Uint8Array(size)], name, { type: 'video/mp4' })
const valid = () => ({
  title: '  Bot kerakmi ',
  caption: ' Matn #karvon ',
  ai_generated: true,
  publish_at: '2026-11-27T19:00',
  video: mp4(),
  cover: null,
})

describe('time helpers', () => {
  it('reads datetime-local as Tashkent time', () => {
    expect(fromLocalInput('2026-11-27T19:00')).toBe('2026-11-27T14:00:00.000Z')
    expect(fromLocalInput('')).toBeNull()
    expect(fromLocalInput('27.11.2026 19:00')).toBeNull()
    expect(toLocalInput('2026-11-27T14:00:00Z')).toBe('2026-11-27T19:00')
  })

  it('suggests tomorrow 19:00', () => {
    expect(defaultPublishAt(NOW)).toBe('2026-11-27T19:00')
    // 00:30 Tashkent on the 27th is still the 26th in UTC: "tomorrow" follows Tashkent
    expect(defaultPublishAt(new Date('2026-11-26T19:30:00Z'))).toBe('2026-11-28T19:00')
    expect(defaultPublishAt()).toMatch(/^\d{4}-\d{2}-\d{2}T19:00$/)
  })
})

describe('postSchema', () => {
  it('accepts a valid form and trims text', () => {
    const parsed = schema.parse(valid())
    expect(parsed.title).toBe('Bot kerakmi')
    expect(parsed.caption).toBe('Matn #karvon')
  })

  it.each([
    [{ title: '  ' }, 'title'],
    [{ caption: '' }, 'caption'],
    [{ caption: 'x'.repeat(2201) }, 'caption'],
    [{ caption: Array.from({ length: 31 }, (_, i) => `#t${i}`).join(' ') }, 'caption'],
    [{ publish_at: '2026-11-26T15:05' }, 'publish_at'],
    [{ publish_at: 'tomorrow' }, 'publish_at'],
    [{ video: null }, 'video'],
    [{ video: mp4(100, 'reel.gif') }, 'video'],
    [{ video: mp4(11 * MB) }, 'video'],
    [{ cover: new File(['x'], 'cover.webp') }, 'cover'],
  ])('rejects %o', (patch, field) => {
    const result = schema.safeParse({ ...valid(), ...patch })
    expect(result.success).toBe(false)
    expect(result.error?.issues[0]?.path[0]).toBe(field)
  })

  it('accepts a cover and counts hashtags', () => {
    const cover = new File(['x'], 'cover.JPG')
    expect(schema.parse({ ...valid(), cover }).cover).toBe(cover)
    expect(hashtagCount('#a #b no # c')).toBe(3)
    expect(hashtagCount('none')).toBe(0)
    expect(postSchema(MB).safeParse({ ...valid(), publish_at: '2000-01-01T10:00' }).success).toBe(false)
  })
})

describe('toFormData', () => {
  it('sends UTC time and files', () => {
    const parsed = schema.parse(valid())
    const data = toFormData(parsed)
    expect(data.get('publish_at')).toBe('2026-11-27T14:00:00.000Z')
    expect(data.get('ai_generated')).toBe('true')
    expect(data.get('cover')).toBeNull()
    expect(data.get('video')).toBeInstanceOf(File)
    const withCover = toFormData({ ...parsed, cover: new File(['x'], 'c.png'), publish_at: 'bad' })
    expect(withCover.get('cover')).toBeInstanceOf(File)
    expect(withCover.get('publish_at')).toBe('')
  })
})

describe('parsePostJson', () => {
  it('reads the factory file', () => {
    const text = JSON.stringify({ title: 'T'.repeat(130), caption: 'C', ai_generated: false, video: 'x.mp4' })
    expect(parsePostJson(text)).toEqual({ title: 'T'.repeat(120), caption: 'C', ai_generated: false })
    expect(parsePostJson(JSON.stringify({ title: 'T', caption: 'C' }))?.ai_generated).toBe(true)
  })

  it.each(['not json', 'null', '42', JSON.stringify({ title: 'T' }), JSON.stringify({ caption: 'C' })])(
    'rejects %s',
    (text) => expect(parsePostJson(text)).toBeNull(),
  )
})

describe('status rules', () => {
  it('has a tone for every status', () => {
    expect(Object.keys(STATUS_TONE).sort()).toEqual([...POST_STATUSES].sort())
  })

  it('matches the server rules', () => {
    expect(POST_STATUSES.filter(canEdit)).toEqual(['draft'])
    expect(POST_STATUSES.filter(canApprove)).toEqual(['draft'])
    expect(POST_STATUSES.filter(canCancel)).toEqual(['draft', 'approved'])
    expect(POST_STATUSES.filter(canDelete)).toEqual(['draft', 'failed', 'cancelled'])
  })

  it('formats sizes', () => {
    expect(formatBytes(100)).toBe('1 KB')
    expect(formatBytes(512 * 1024)).toBe('512 KB')
    expect(formatBytes(2.8 * MB)).toBe('2.8 MB')
  })
})

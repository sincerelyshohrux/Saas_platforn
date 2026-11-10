import { describe, expect, it } from 'vitest'

import { isInUzbekistan, parseCoordinates } from './geo'

const TASHKENT = { lat: '41.311081', lng: '69.240562' }

describe('parseCoordinates', () => {
  it.each([
    ['41.311081, 69.240562'],
    ['41.311081 69.240562'],
    ['41.311081,69.240562'],
    ['geo:41.311081,69.240562'],
    ['https://www.google.com/maps/@41.311081,69.240562,17z'],
    ['https://www.google.com/maps?q=41.311081,69.240562'],
    ['https://maps.google.com/?q=41.311081%2C69.240562'],
    ['https://www.google.com/maps/search/?api=1&query=41.311081,69.240562'],
    ['https://yandex.uz/maps/?ll=69.240562%2C41.311081&z=17'],
    ['https://yandex.ru/maps/?pt=69.240562,41.311081&z=16&l=map'],
    ['https://www.openstreetmap.org/?mlat=41.311081&mlon=69.240562#map=17/41.311081/69.240562'],
    ['https://www.openstreetmap.org/#map=17/41.311081/69.240562'],
    ['https://2gis.uz/tashkent/geo/69.240562,41.311081'],
  ])('%s', (input) => {
    expect(parseCoordinates(input)).toEqual({ ok: true, value: TASHKENT })
  })

  it('prefers the exact Google pin over the viewport centre', () => {
    const link =
      'https://www.google.com/maps/place/Tashkent/@41.2,69.1,12z/data=!3m1!4b1!4m6!3m5!1s0x0:0x0!8m2!3d41.311081!4d69.240562'
    expect(parseCoordinates(link)).toEqual({ ok: true, value: TASHKENT })
  })

  it('recognizes short links that cannot be resolved', () => {
    expect(parseCoordinates('https://maps.app.goo.gl/AbC123')).toEqual({ ok: false, reason: 'short_link' })
  })

  it.each([[''], ['hello'], ['95, 69'], ['41.3, 200'], ['https://example.com']])('rejects %j', (input) => {
    expect(parseCoordinates(input).ok).toBe(false)
  })
})

describe('isInUzbekistan', () => {
  it('accepts Tashkent and Nukus, rejects Moscow', () => {
    expect(isInUzbekistan(TASHKENT)).toBe(true)
    expect(isInUzbekistan({ lat: '42.46', lng: '59.61' })).toBe(true)
    expect(isInUzbekistan({ lat: '55.75', lng: '37.61' })).toBe(false)
  })
})

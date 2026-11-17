import { describe, expect, it } from 'vitest'

import { formatKg, loadPercent, navigationLinks, courierBase, vehicleLabel } from './navigation'

describe('delivery helpers', () => {
  it('builds navigation deep links', () => {
    const links = navigationLinks('41.3111', '69.2797')
    expect(links.map((link) => link.key)).toEqual(['yandex_nav', 'yandex_maps', 'google'])
    expect(links[0]?.href).toBe('yandexnavi://build_route_on_map?lat_to=41.311100&lon_to=69.279700')
    expect(links[2]?.href).toContain('destination=41.311100,69.279700')
  })

  it('formats weight and load', () => {
    expect(formatKg('22.500')).toBe('22,5 kg')
    expect(formatKg('3.000')).toBe('3 kg')
    expect(formatKg(null)).toBe('—')
    expect(loadPercent('450', '500')).toBe(90)
    expect(loadPercent('600', '500')).toBe(120)
    expect(loadPercent('10', null)).toBeNull()
  })
})

describe('courier pages', () => {
  it('keeps agents and the shop admin under /shop and drivers in their app', () => {
    expect(courierBase('/shop/my-trips').trip('t1')).toBe('/shop/my-trips/t1')
    expect(courierBase('/shop/my-trips/t1').list).toBe('/shop/my-trips')
    expect(courierBase('/driver').trip('t1')).toBe('/driver/trips/t1')
    expect(courierBase('/driver/trips/t1').list).toBe('/driver')
  })

  it('labels a trip without a vehicle as own transport', () => {
    expect(vehicleLabel(null, 'Own')).toBe('Own')
    expect(vehicleLabel({ name: 'Damas', plate_display: '01 A 123 BC' }, 'Own')).toBe('Damas · 01 A 123 BC')
  })
})

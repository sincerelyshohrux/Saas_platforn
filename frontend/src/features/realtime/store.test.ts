import { beforeEach, describe, expect, it } from 'vitest'

import { useRealtimeStore, type OrderEvent } from './store'

const event = (id: string): OrderEvent => ({
  id,
  number: 1,
  customer_name: 'Ali',
  total: '1000.00',
  source: 'telegram',
  created_by_name: 'Ali',
  created_at: '2026-11-11T10:00:00Z',
})

describe('realtime store', () => {
  beforeEach(() => useRealtimeStore.setState({ toasts: [], unseen: 0, seen: new Set() }))

  it('counts an order once even if the socket and the poll both deliver it', () => {
    const { push } = useRealtimeStore.getState()
    expect(push(event('a'))).toBe(true)
    expect(push(event('a'))).toBe(false)
    expect(useRealtimeStore.getState().unseen).toBe(1)
  })

  it('keeps at most four toasts, newest first, and resets the badge', () => {
    const { push, markSeen } = useRealtimeStore.getState()
    for (const id of ['a', 'b', 'c', 'd', 'e']) push(event(id))
    expect(useRealtimeStore.getState().toasts.map((toast) => toast.id)).toEqual(['e', 'd', 'c', 'b'])
    markSeen()
    expect(useRealtimeStore.getState().unseen).toBe(0)
  })
})

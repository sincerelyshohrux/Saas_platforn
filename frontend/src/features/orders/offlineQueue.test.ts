import { describe, expect, it } from 'vitest'

import { afterAttempt, type OfflineDraft } from './offlineQueue'

const draft: OfflineDraft = {
  key: 'k1',
  userId: 'u1',
  input: {
    customer_id: 'c1',
    items: [{ product_id: 'p1', quantity: '2' }],
    paid_amount: '0.00',
    comment: '',
  },
  customerName: 'Anvar',
  total: '25000.00',
  createdAt: '2026-11-10T10:00:00.000Z',
  status: 'pending',
}

describe('offline draft outcomes', () => {
  it('removes a draft the server accepted', () => {
    expect(afterAttempt(draft, { ok: true })).toEqual({ action: 'remove' })
  })

  it.each([0, 500, 503, 429, 409])('keeps the draft pending on status %s', (status) => {
    const result = afterAttempt(
      { ...draft, status: 'rejected', error: 'old' },
      { ok: false, status, message: 'x' },
    )
    expect(result).toEqual({ action: 'keep', draft: { ...draft, status: 'pending', error: undefined } })
  })

  it.each([400, 403, 404, 422])('marks the draft rejected on status %s', (status) => {
    const result = afterAttempt(draft, { ok: false, status, message: "Omborda yetarli mahsulot yo'q." })
    expect(result).toEqual({
      action: 'keep',
      draft: { ...draft, status: 'rejected', error: "Omborda yetarli mahsulot yo'q." },
    })
  })
})

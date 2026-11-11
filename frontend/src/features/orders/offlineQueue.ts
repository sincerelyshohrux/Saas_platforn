/**
 * Offline order drafts (agents). A draft keeps its pre-generated Idempotency-Key, so sending it twice
 * (flaky network, two tabs) can never create two orders. Stored in IndexedDB per user.
 */
import type { OrderInput } from './types'

export interface OfflineDraft {
  /** Idempotency-Key and primary key. */
  key: string
  userId: string
  input: OrderInput
  customerName: string
  /** Local estimate (prices at the time of entry, no bonus). The server decides the real total. */
  total: string
  createdAt: string
  status: 'pending' | 'rejected'
  error?: string
}

const DB_NAME = 'savdo-offline'
const STORE = 'orders'

function open(): Promise<IDBDatabase> {
  return new Promise((resolve, reject) => {
    const request = indexedDB.open(DB_NAME, 1)
    request.onupgradeneeded = () => {
      request.result.createObjectStore(STORE, { keyPath: 'key' })
    }
    request.onsuccess = () => resolve(request.result)
    request.onerror = () => reject(request.error ?? new Error('IndexedDB unavailable'))
  })
}

async function run<T>(
  mode: IDBTransactionMode,
  action: (store: IDBObjectStore) => IDBRequest<T>,
): Promise<T> {
  const db = await open()
  try {
    return await new Promise<T>((resolve, reject) => {
      const request = action(db.transaction(STORE, mode).objectStore(STORE))
      request.onsuccess = () => resolve(request.result)
      request.onerror = () => reject(request.error ?? new Error('IndexedDB error'))
    })
  } finally {
    db.close()
  }
}

export async function listDrafts(userId: string): Promise<OfflineDraft[]> {
  const all = await run<OfflineDraft[]>('readonly', (store) => store.getAll() as IDBRequest<OfflineDraft[]>)
  return all.filter((draft) => draft.userId === userId).sort((a, b) => a.createdAt.localeCompare(b.createdAt))
}

export async function saveDraft(draft: OfflineDraft): Promise<void> {
  await run('readwrite', (store) => store.put(draft))
}

export async function removeDraft(key: string): Promise<void> {
  await run('readwrite', (store) => store.delete(key))
}

/** What to do with a draft after a send attempt (pure; tested). */
export function afterAttempt(
  draft: OfflineDraft,
  outcome: { ok: true } | { ok: false; status: number; message: string },
): { action: 'remove' } | { action: 'keep'; draft: OfflineDraft } {
  if (outcome.ok) return { action: 'remove' }
  // No response / server down / throttled / still processing: try again later, unchanged.
  if (outcome.status === 0 || outcome.status >= 500 || outcome.status === 429 || outcome.status === 409) {
    return { action: 'keep', draft: { ...draft, status: 'pending', error: undefined } }
  }
  // The server answered "no" (stock, inactive product, validation): show it, never resend silently.
  return { action: 'keep', draft: { ...draft, status: 'rejected', error: outcome.message } }
}

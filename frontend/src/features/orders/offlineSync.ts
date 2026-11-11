import { useQuery, useQueryClient } from '@tanstack/react-query'
import { useCallback, useEffect, useRef } from 'react'

import { useAuthStore } from '@/features/auth/store'
import { toApiError } from '@/shared/api/errors'
import { errorMessage } from '@/shared/i18n'

import { createOrder } from './api'
import { afterAttempt, listDrafts, removeDraft, saveDraft, type OfflineDraft } from './offlineQueue'

const DRAFTS_KEY = ['orders', 'offline'] as const
const RETRY_MS = 30_000

export function useOfflineDrafts() {
  const userId = useAuthStore((state) => state.user?.id ?? null)
  return useQuery({
    queryKey: [...DRAFTS_KEY, userId],
    queryFn: () => (userId ? listDrafts(userId).catch(() => [] as OfflineDraft[]) : []),
    enabled: userId !== null,
    staleTime: Infinity,
  })
}

/** Sends pending drafts one by one; rejected drafts wait for the user (retry or delete). */
export function useOfflineSync(enabled: boolean) {
  const userId = useAuthStore((state) => state.user?.id ?? null)
  const queryClient = useQueryClient()
  const running = useRef(false)

  const sync = useCallback(
    async (includeRejected = false) => {
      if (!userId || running.current || !navigator.onLine) return
      running.current = true
      try {
        const drafts = await listDrafts(userId)
        let sent = 0
        for (const draft of drafts) {
          if (draft.status === 'rejected' && !includeRejected) continue
          let outcome: Parameters<typeof afterAttempt>[1]
          try {
            await createOrder(draft.input, draft.key)
            outcome = { ok: true }
          } catch (error) {
            const apiError = toApiError(error)
            const details = Object.values(apiError.fields).flat().join(' ')
            outcome = {
              ok: false,
              status: apiError.status,
              message: details || errorMessage(apiError.code, apiError.message),
            }
          }
          const result = afterAttempt(draft, outcome)
          if (result.action === 'remove') {
            await removeDraft(draft.key)
            sent += 1
          } else {
            await saveDraft(result.draft)
            if (!outcome.ok && outcome.status === 0) break // still offline: stop trying
          }
        }
        await queryClient.invalidateQueries({ queryKey: DRAFTS_KEY })
        if (sent > 0) {
          for (const queryKey of [
            ['orders'],
            ['products'],
            ['customers'],
            ['debts'],
            ['bonuses'],
            ['analytics'],
          ]) {
            void queryClient.invalidateQueries({ queryKey })
          }
        }
      } catch {
        // IndexedDB unavailable (private mode): nothing queued, nothing to send.
      } finally {
        running.current = false
      }
    },
    [queryClient, userId],
  )

  useEffect(() => {
    if (!enabled) return
    void sync()
    const onOnline = () => void sync()
    window.addEventListener('online', onOnline)
    const timer = setInterval(() => void sync(), RETRY_MS)
    return () => {
      window.removeEventListener('online', onOnline)
      clearInterval(timer)
    }
  }, [enabled, sync])

  return sync
}

/** Store a new draft (timestamped here, outside React render code). */
export async function queueDraft(draft: Omit<OfflineDraft, 'createdAt' | 'status'>): Promise<void> {
  await saveDraft({ ...draft, createdAt: new Date().toISOString(), status: 'pending' })
}

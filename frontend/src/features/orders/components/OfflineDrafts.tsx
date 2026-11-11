import { useQueryClient } from '@tanstack/react-query'
import { useTranslation } from 'react-i18next'

import { Badge } from '@/shared/ui/Badge'
import { Button } from '@/shared/ui/Button'
import { formatDateTime } from '@/shared/utils/date'
import { formatMoney } from '@/shared/utils/money'

import { removeDraft } from '../offlineQueue'
import { useOfflineDrafts, useOfflineSync } from '../offlineSync'

/** Orders entered without internet: waiting to be sent, or refused by the server with the reason. */
export function OfflineDrafts() {
  const { t } = useTranslation()
  const drafts = useOfflineDrafts()
  const sync = useOfflineSync(false)
  const queryClient = useQueryClient()
  const rows = drafts.data ?? []
  if (rows.length === 0) return null

  return (
    <section className="card flex flex-col gap-3 border-amber-500/30 p-4" data-testid="offline-drafts">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div>
          <h2 className="text-sm font-semibold">{t('orders.offline_title', { count: rows.length })}</h2>
          <p className="text-xs text-muted">{t('orders.offline_hint')}</p>
        </div>
        <Button size="sm" variant="secondary" onClick={() => void sync(true)}>
          {t('orders.offline_send')}
        </Button>
      </div>
      <ul className="flex flex-col divide-y divide-line">
        {rows.map((draft) => (
          <li key={draft.key} className="flex flex-wrap items-center justify-between gap-3 py-2 text-sm">
            <div className="min-w-0">
              <p className="font-medium">
                {draft.customerName} · <span className="tabular-nums">≈ {formatMoney(draft.total)}</span>
              </p>
              <p className="text-xs text-faint">{formatDateTime(draft.createdAt)}</p>
              {draft.error && <p className="text-xs text-red-600 dark:text-red-400">{draft.error}</p>}
            </div>
            <div className="flex items-center gap-2">
              <Badge tone={draft.status === 'rejected' ? 'danger' : 'warning'} dot>
                {draft.status === 'rejected' ? t('orders.offline_rejected') : t('orders.offline_pending')}
              </Badge>
              <Button
                size="sm"
                variant="ghost"
                onClick={() =>
                  void removeDraft(draft.key).then(() =>
                    queryClient.invalidateQueries({ queryKey: ['orders', 'offline'] }),
                  )
                }
              >
                {t('orders.offline_delete')}
              </Button>
            </div>
          </li>
        ))}
      </ul>
    </section>
  )
}

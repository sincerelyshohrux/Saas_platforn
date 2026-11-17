import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'
import { useTranslation } from 'react-i18next'

import { toApiError } from '@/shared/api/errors'
import { errorMessage } from '@/shared/i18n'
import { Alert } from '@/shared/ui/Alert'
import { Badge } from '@/shared/ui/Badge'
import { ConfirmDialog } from '@/shared/ui/ConfirmDialog'
import { Panel } from '@/shared/ui/PageHeader'
import { Skeleton } from '@/shared/ui/Skeleton'
import { Switch } from '@/shared/ui/Switch'

import { getAdminBot, setAdminBotEnabled, telegramKeys } from '../api'

/** Owner settings: stop the whole Telegram bot (e.g. while updating), and start it again. */
export function AdminBotPanel() {
  const { t } = useTranslation()
  const queryClient = useQueryClient()
  const [confirmOff, setConfirmOff] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const state = useQuery({ queryKey: telegramKeys.admin, queryFn: getAdminBot })
  const mutation = useMutation({
    mutationFn: setAdminBotEnabled,
    onMutate: () => setError(null),
    onSuccess: (data) => {
      setConfirmOff(false)
      queryClient.setQueryData(telegramKeys.admin, data)
    },
    onError: (err) => {
      const apiError = toApiError(err)
      setError(errorMessage(apiError.code, apiError.message))
    },
  })
  const data = state.data

  return (
    <Panel
      title={t('telegram.admin_title')}
      subtitle={t('telegram.admin_subtitle')}
      action={
        data && (
          <Badge tone={data.enabled ? 'success' : 'warning'} dot>
            {data.enabled ? t('telegram.bot_running') : t('telegram.bot_stopped')}
          </Badge>
        )
      }
    >
      <div className="flex flex-col gap-3 px-5 pb-5 text-sm" data-testid="admin-bot-panel">
        {error && <Alert tone="error">{error}</Alert>}
        {state.isPending ? (
          <Skeleton className="h-16" />
        ) : state.isError || !data ? (
          <Alert tone="error">{t('common.load_error')}</Alert>
        ) : (
          <>
            {!data.configured && <Alert tone="warning">{t('telegram.not_configured')}</Alert>}
            <div className="flex items-start justify-between gap-4 rounded-xl border border-line p-3">
              <div>
                <p className="font-medium">
                  {t('telegram.admin_switch')}
                  {data.bot_username && <span className="ml-2 text-xs text-muted">@{data.bot_username}</span>}
                </p>
                <p className="text-xs text-muted">{t('telegram.admin_switch_hint')}</p>
              </div>
              <Switch
                label={t('telegram.admin_switch')}
                checked={data.enabled}
                disabled={mutation.isPending}
                onChange={(enabled) => (enabled ? mutation.mutate(true) : setConfirmOff(true))}
              />
            </div>
            {!data.enabled && <Alert tone="warning">{t('telegram.admin_stopped_note')}</Alert>}
            {data.paused_shops > 0 && (
              <p className="text-xs text-muted">{t('telegram.paused_shops', { count: data.paused_shops })}</p>
            )}
          </>
        )}
      </div>
      <ConfirmDialog
        open={confirmOff}
        title={t('telegram.admin_off_title')}
        tone="danger"
        confirmLabel={t('telegram.admin_off_confirm')}
        pending={mutation.isPending}
        onClose={() => setConfirmOff(false)}
        onConfirm={() => mutation.mutate(false)}
      >
        {t('telegram.admin_off_text')}
      </ConfirmDialog>
    </Panel>
  )
}

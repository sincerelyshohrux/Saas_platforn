import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useTranslation } from 'react-i18next'

import { useAuthStore } from '@/features/auth/store'
import { getTelegramStatus, telegramKeys } from '@/features/telegram/api'
import { toApiError } from '@/shared/api/errors'
import { errorMessage } from '@/shared/i18n'
import { Alert } from '@/shared/ui/Alert'
import { Panel } from '@/shared/ui/PageHeader'
import { Skeleton } from '@/shared/ui/Skeleton'
import { Switch } from '@/shared/ui/Switch'

import { getShopSettings, updateShopSettings } from '../api'

/** Shop admin: the 20:00 end-of-day summary in Telegram (on by default, saved on toggle). */
export function DailyReportPanel() {
  const { t } = useTranslation()
  const queryClient = useQueryClient()
  const readOnly = useAuthStore((state) => Boolean(state.user?.subscription_read_only))
  const shop = useQuery({ queryKey: ['shop', 'settings'], queryFn: getShopSettings })
  const telegram = useQuery({ queryKey: telegramKeys.status, queryFn: getTelegramStatus })
  const mutation = useMutation({
    mutationFn: (enabled: boolean) => updateShopSettings({ daily_report_enabled: enabled }),
    onSuccess: (updated) => queryClient.setQueryData(['shop', 'settings'], updated),
  })
  const error = mutation.error ? toApiError(mutation.error) : null

  return (
    <Panel title={t('settings.daily_title')}>
      <div className="flex flex-col gap-3 px-5 pb-5">
        {shop.isPending ? (
          <Skeleton className="h-20" />
        ) : shop.isError ? (
          <Alert tone="error">{t('common.load_error')}</Alert>
        ) : (
          <div className="flex items-start justify-between gap-4 rounded-xl border border-line p-4">
            <div className="flex flex-col gap-1">
              <p className="text-sm font-medium">{t('settings.daily_label')}</p>
              <p className="text-xs text-muted">{t('settings.daily_hint')}</p>
            </div>
            <Switch
              checked={mutation.isPending ? Boolean(mutation.variables) : shop.data.daily_report_enabled}
              onChange={(value) => mutation.mutate(value)}
              label={t('settings.daily_label')}
              disabled={readOnly || mutation.isPending}
            />
          </div>
        )}
        {telegram.data && !telegram.data.linked && shop.data?.daily_report_enabled && (
          <Alert tone="info">{t('settings.daily_no_telegram')}</Alert>
        )}
        {error && <Alert tone="error">{errorMessage(error.code, error.message)}</Alert>}
      </div>
    </Panel>
  )
}

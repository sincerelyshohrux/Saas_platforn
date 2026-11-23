import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'
import { useTranslation } from 'react-i18next'

import { useAuthStore } from '@/features/auth/store'
import { toApiError } from '@/shared/api/errors'
import { errorMessage } from '@/shared/i18n'
import { Alert } from '@/shared/ui/Alert'
import { Button } from '@/shared/ui/Button'
import { Input } from '@/shared/ui/Input'
import { Panel } from '@/shared/ui/PageHeader'
import { Skeleton } from '@/shared/ui/Skeleton'
import { Switch } from '@/shared/ui/Switch'

import { getShopSettings, updateShopSettings, type ShopSettings } from '../api'

/** Shop admin: how long a new debt has before it is due, and Telegram reminders to customers. */
export function CreditTermsPanel() {
  const { t } = useTranslation()
  const shop = useQuery({ queryKey: ['shop', 'settings'], queryFn: getShopSettings })
  return (
    <Panel title={t('settings.credit_title')} subtitle={t('settings.credit_subtitle')}>
      {shop.isPending ? (
        <div className="px-5 pb-5">
          <Skeleton className="h-28" />
        </div>
      ) : shop.isError ? (
        <div className="px-5 pb-5">
          <Alert tone="error">{t('common.load_error')}</Alert>
        </div>
      ) : (
        <CreditTermsForm shop={shop.data} />
      )}
    </Panel>
  )
}

function CreditTermsForm({ shop }: { shop: ShopSettings }) {
  const { t } = useTranslation()
  const queryClient = useQueryClient()
  const readOnly = useAuthStore((state) => Boolean(state.user?.subscription_read_only))
  const [days, setDays] = useState(String(shop.debt_term_days))
  const [reminders, setReminders] = useState(shop.debt_reminders_enabled)
  const [daysError, setDaysError] = useState<string | null>(null)
  const [notice, setNotice] = useState<{ tone: 'success' | 'error'; text: string } | null>(null)
  const mutation = useMutation({
    mutationFn: updateShopSettings,
    onSuccess: (updated) => {
      queryClient.setQueryData(['shop', 'settings'], updated)
      setNotice({ tone: 'success', text: t('settings.saved') })
    },
    onError: (error) => {
      const apiError = toApiError(error)
      setNotice({
        tone: 'error',
        text: Object.values(apiError.fields).flat()[0] ?? errorMessage(apiError.code, apiError.message),
      })
    },
  })

  function save() {
    setNotice(null)
    const value = Number(days)
    if (!/^\d+$/.test(days.trim()) || value < 1 || value > 365) {
      setDaysError(t('settings.credit_days_invalid'))
      return
    }
    setDaysError(null)
    mutation.mutate({ debt_term_days: value, debt_reminders_enabled: reminders })
  }

  return (
    <form
      className="flex flex-col gap-4 px-5 pb-5"
      onSubmit={(event) => {
        event.preventDefault()
        save()
      }}
    >
      {notice && <Alert tone={notice.tone}>{notice.text}</Alert>}
      <div className="grid gap-4 sm:grid-cols-2">
        <Input
          label={t('settings.credit_days')}
          hint={t('settings.credit_days_hint')}
          inputMode="numeric"
          value={days}
          onChange={(event) => setDays(event.target.value)}
          error={daysError ?? undefined}
          disabled={readOnly}
        />
      </div>
      <div className="flex items-start justify-between gap-4 rounded-xl border border-line p-4">
        <div className="flex flex-col gap-1">
          <p className="text-sm font-medium">{t('settings.credit_reminders')}</p>
          <p className="text-xs text-muted">{t('settings.credit_reminders_hint')}</p>
        </div>
        <Switch
          checked={reminders}
          onChange={setReminders}
          label={t('settings.credit_reminders')}
          disabled={readOnly}
        />
      </div>
      {!readOnly && (
        <Button type="submit" loading={mutation.isPending} className="self-start">
          {t('settings.save')}
        </Button>
      )}
    </form>
  )
}

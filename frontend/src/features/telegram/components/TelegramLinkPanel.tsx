import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'
import { useTranslation } from 'react-i18next'

import { useAuthStore } from '@/features/auth/store'
import { toApiError } from '@/shared/api/errors'
import { errorMessage } from '@/shared/i18n'
import { Alert } from '@/shared/ui/Alert'
import { Badge } from '@/shared/ui/Badge'
import { Button } from '@/shared/ui/Button'
import { ConfirmDialog } from '@/shared/ui/ConfirmDialog'
import { CopyButton } from '@/shared/ui/CopyButton'
import { Panel } from '@/shared/ui/PageHeader'
import { Skeleton } from '@/shared/ui/Skeleton'
import { Switch } from '@/shared/ui/Switch'
import { formatDateTime } from '@/shared/utils/date'

import {
  createTelegramLink,
  getTelegramStatus,
  setShopBotEnabled,
  telegramKeys,
  unlinkTelegram,
  type TelegramLink,
} from '../api'

/** Settings card: link the signed-in staff account to the shop's Telegram bot. */
export function TelegramLinkPanel() {
  const { t } = useTranslation()
  const queryClient = useQueryClient()
  const role = useAuthStore((state) => state.user?.role)
  const [link, setLink] = useState<TelegramLink | null>(null)
  const [confirm, setConfirm] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const status = useQuery({
    queryKey: telegramKeys.status,
    queryFn: getTelegramStatus,
    // While a deep link is on screen, watch for the bot to confirm the link.
    refetchInterval: (query) => (link && !query.state.data?.linked ? 3000 : false),
  })
  const linked = Boolean(status.data?.linked)

  const onError = (err: unknown) => {
    const apiError = toApiError(err)
    setError(errorMessage(apiError.code, apiError.message))
  }
  const create = useMutation({
    mutationFn: createTelegramLink,
    onMutate: () => setError(null),
    onSuccess: setLink,
    onError,
  })
  const unlink = useMutation({
    mutationFn: unlinkTelegram,
    onMutate: () => setError(null),
    onSuccess: async () => {
      setConfirm(false)
      setLink(null)
      await queryClient.invalidateQueries({ queryKey: telegramKeys.status })
    },
    onError,
  })

  const toggleShop = useMutation({
    mutationFn: setShopBotEnabled,
    onMutate: () => setError(null),
    onSuccess: async () => {
      setLink(null)
      await queryClient.invalidateQueries({ queryKey: telegramKeys.status })
    },
    onError,
  })
  const isAdmin = role === 'SHOP_ADMIN'
  const paused = status.data ? !status.data.bot_enabled || !status.data.shop_enabled : false

  const hint =
    role === 'SUPER_ADMIN'
      ? t('telegram.hint_owner')
      : role === 'SHOP_ADMIN'
        ? t('telegram.hint_admin')
        : t('telegram.hint_field')

  return (
    <Panel
      title={t('telegram.title')}
      subtitle={t('telegram.subtitle')}
      action={
        status.data &&
        (linked ? (
          <Badge tone="success" dot>
            {t('telegram.linked')}
          </Badge>
        ) : (
          <Badge tone="neutral">{t('telegram.not_linked')}</Badge>
        ))
      }
    >
      <div className="flex flex-col gap-3 px-5 pb-5 text-sm" data-testid="telegram-panel">
        {error && <Alert tone="error">{error}</Alert>}
        {status.data && isAdmin && status.data.configured && (
          <div className="flex items-start justify-between gap-4 rounded-xl border border-line p-3">
            <div>
              <p className="font-medium">{t('telegram.shop_switch')}</p>
              <p className="text-xs text-muted">{t('telegram.shop_switch_hint')}</p>
            </div>
            <Switch
              label={t('telegram.shop_switch')}
              checked={status.data.shop_enabled}
              disabled={toggleShop.isPending}
              onChange={(enabled) => toggleShop.mutate(enabled)}
            />
          </div>
        )}
        {status.data && !status.data.bot_enabled && (
          <Alert tone="warning">{t('telegram.platform_paused')}</Alert>
        )}
        {status.data && status.data.bot_enabled && !status.data.shop_enabled && (
          <Alert tone="warning">
            {isAdmin ? t('telegram.shop_paused_admin') : t('telegram.shop_paused')}
          </Alert>
        )}
        {status.isPending ? (
          <Skeleton className="h-16" />
        ) : status.isError ? (
          <Alert tone="error">{t('common.load_error')}</Alert>
        ) : !status.data.configured ? (
          <Alert tone="warning">{t('telegram.not_configured')}</Alert>
        ) : linked ? (
          <>
            <p className="text-muted">{t('telegram.linked_text', { bot: `@${status.data.bot_username}` })}</p>
            <p className="text-xs text-faint">{hint}</p>
            <div className="flex flex-wrap gap-2">
              <a
                className="inline-flex h-8 items-center rounded-lg border border-line bg-field px-3 text-xs font-medium hover:bg-subtle"
                href={`https://t.me/${status.data.bot_username}`}
                target="_blank"
                rel="noreferrer"
              >
                {t('telegram.open_bot')}
              </a>
              <Button
                variant="ghost"
                size="sm"
                className="text-red-600 dark:text-red-400"
                onClick={() => setConfirm(true)}
              >
                {t('telegram.unlink')}
              </Button>
            </div>
          </>
        ) : link ? (
          <>
            <ol className="list-decimal space-y-1 pl-5 text-muted">
              <li>{t('telegram.step_open')}</li>
              <li>{t('telegram.step_start')}</li>
            </ol>
            <div className="flex flex-wrap items-center gap-2">
              <a
                className="inline-flex h-10 items-center rounded-xl bg-[#229ED9] px-4 text-sm font-semibold text-white hover:bg-[#1c8cc2]"
                href={link.url}
                target="_blank"
                rel="noreferrer"
              >
                {t('telegram.open_bot')}
              </a>
              <CopyButton text={link.url} />
            </div>
            <p className="text-xs text-faint">
              {t('telegram.link_expires', { time: formatDateTime(link.expires_at) })} ·{' '}
              {t('telegram.waiting')}
            </p>
          </>
        ) : (
          <>
            <p className="text-muted">{hint}</p>
            <Button
              className="self-start"
              loading={create.isPending}
              disabled={paused}
              onClick={() => create.mutate()}
            >
              {t('telegram.link')}
            </Button>
          </>
        )}
      </div>
      <ConfirmDialog
        open={confirm}
        title={t('telegram.unlink')}
        tone="danger"
        confirmLabel={t('telegram.unlink')}
        pending={unlink.isPending}
        onClose={() => setConfirm(false)}
        onConfirm={() => unlink.mutate()}
      >
        {t('telegram.unlink_text')}
      </ConfirmDialog>
    </Panel>
  )
}

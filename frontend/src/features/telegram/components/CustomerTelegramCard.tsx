import { useMutation, useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'
import { useTranslation } from 'react-i18next'

import type { Customer } from '@/features/customers/types'
import { toApiError } from '@/shared/api/errors'
import { errorMessage } from '@/shared/i18n'
import { Alert } from '@/shared/ui/Alert'
import { Badge } from '@/shared/ui/Badge'
import { Button } from '@/shared/ui/Button'
import { ConfirmDialog } from '@/shared/ui/ConfirmDialog'
import { CopyButton } from '@/shared/ui/CopyButton'
import { Modal } from '@/shared/ui/Modal'
import { formatDateTime } from '@/shared/utils/date'

import {
  createCustomerInvite,
  svgDataUri,
  telegramShareUrl,
  unlinkCustomerTelegram,
  type CustomerInvite,
} from '../api'

/** Customer info row: Telegram state plus invite (QR / link) and unlink actions. Admin only. */
export function CustomerTelegramCard({ customer }: { customer: Customer }) {
  const { t } = useTranslation()
  const queryClient = useQueryClient()
  const [invite, setInvite] = useState<CustomerInvite | null>(null)
  const [confirm, setConfirm] = useState(false)
  const [error, setError] = useState<string | null>(null)

  const onError = (err: unknown) => {
    const apiError = toApiError(err)
    setError(errorMessage(apiError.code, apiError.message))
  }
  const create = useMutation({
    mutationFn: () => createCustomerInvite(customer.id),
    onMutate: () => setError(null),
    onSuccess: setInvite,
    onError,
  })
  const unlink = useMutation({
    mutationFn: () => unlinkCustomerTelegram(customer.id),
    onMutate: () => setError(null),
    onSuccess: async () => {
      setConfirm(false)
      await queryClient.invalidateQueries({ queryKey: ['customers'] })
    },
    onError,
  })

  return (
    <div data-testid="customer-telegram">
      <div className="flex flex-wrap items-center gap-2">
        {customer.telegram_linked ? (
          <Badge tone="success" dot>
            {t('telegram.customer_linked')}
          </Badge>
        ) : (
          <Badge tone="neutral">{t('telegram.not_linked')}</Badge>
        )}
        {customer.telegram_username && <span className="text-muted">@{customer.telegram_username}</span>}
      </div>
      {error && (
        <div className="mt-2">
          <Alert tone="error">{error}</Alert>
        </div>
      )}
      <div className="mt-2 flex flex-wrap gap-2">
        <Button size="sm" variant="secondary" loading={create.isPending} onClick={() => create.mutate()}>
          {customer.telegram_linked ? t('telegram.invite_again') : t('telegram.invite')}
        </Button>
        {customer.telegram_linked && (
          <Button
            size="sm"
            variant="ghost"
            className="text-red-600 dark:text-red-400"
            onClick={() => setConfirm(true)}
          >
            {t('telegram.unlink')}
          </Button>
        )}
      </div>

      <Modal open={invite !== null} title={t('telegram.invite_title')} onClose={() => setInvite(null)}>
        {invite && (
          <div className="flex flex-col items-center gap-4 text-center text-sm" data-testid="invite-modal">
            <p className="text-muted">{t('telegram.invite_text', { name: customer.name })}</p>
            <img
              src={svgDataUri(invite.qr_svg)}
              alt={t('telegram.qr_alt')}
              className="size-56 rounded-xl bg-white p-2"
            />
            <code className="w-full truncate rounded-lg bg-subtle px-3 py-2 text-xs">{invite.url}</code>
            <div className="flex flex-wrap justify-center gap-2">
              <CopyButton text={invite.url} />
              <a
                className="inline-flex h-8 items-center rounded-lg bg-[#229ED9] px-3 text-xs font-semibold text-white hover:bg-[#1c8cc2]"
                href={telegramShareUrl(invite.url, t('telegram.share_text', { name: customer.name }))}
                target="_blank"
                rel="noreferrer"
              >
                {t('telegram.share')}
              </a>
            </div>
            <p className="text-xs text-faint">
              {t('telegram.invite_expires', { time: formatDateTime(invite.expires_at) })}
            </p>
          </div>
        )}
      </Modal>

      <ConfirmDialog
        open={confirm}
        title={t('telegram.unlink')}
        tone="danger"
        confirmLabel={t('telegram.unlink')}
        pending={unlink.isPending}
        onClose={() => setConfirm(false)}
        onConfirm={() => unlink.mutate()}
      >
        {t('telegram.customer_unlink_text', { name: customer.name })}
      </ConfirmDialog>
    </div>
  )
}

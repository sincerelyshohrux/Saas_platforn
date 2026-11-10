import { useState } from 'react'
import { useTranslation } from 'react-i18next'

import { toApiError } from '@/shared/api/errors'
import { errorMessage } from '@/shared/i18n'
import { Alert } from '@/shared/ui/Alert'
import { Button } from '@/shared/ui/Button'
import { Modal } from '@/shared/ui/Modal'

import { useResetShopPassword } from '../hooks'
import type { Shop } from '../types'
import { TempPasswordView } from './TempPasswordView'

/** Inline confirmation → one-time password, all inside one modal (no nested dialogs). */
export function ResetPasswordModal({ shop, onClose }: { shop: Shop | null; onClose: () => void }) {
  const { t } = useTranslation()
  const mutation = useResetShopPassword()
  const [password, setPassword] = useState<string | null>(null)
  const [error, setError] = useState<string | null>(null)

  if (!shop) return null
  const username = shop.admin?.username ?? '—'

  function close() {
    setPassword(null)
    setError(null)
    mutation.reset()
    onClose()
  }

  async function confirm() {
    if (!shop) return
    setError(null)
    try {
      const temp = await mutation.mutateAsync(shop.id)
      setPassword(temp)
      mutation.reset()
    } catch (err) {
      const apiError = toApiError(err)
      setError(errorMessage(apiError.code, apiError.message))
    }
  }

  return (
    <Modal
      open
      title={password ? t('shops.temp_title') : t('shops.reset_title')}
      onClose={close}
      dismissible={!mutation.isPending}
      footer={
        password ? (
          <Button onClick={close}>{t('shops.temp_done')}</Button>
        ) : (
          <>
            <Button variant="secondary" onClick={close} disabled={mutation.isPending}>
              {t('common.cancel')}
            </Button>
            <Button variant="danger" onClick={() => void confirm()} loading={mutation.isPending}>
              {t('shops.reset_submit')}
            </Button>
          </>
        )
      }
    >
      {password ? (
        <TempPasswordView
          intro={t('shops.temp_reset')}
          username={username}
          password={password}
          shopName={shop.name}
        />
      ) : (
        <div className="flex flex-col gap-3">
          {error && <Alert tone="error">{error}</Alert>}
          <p className="text-sm">{t('shops.reset_text', { name: shop.name, username })}</p>
        </div>
      )}
    </Modal>
  )
}

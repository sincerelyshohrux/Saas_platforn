import { useTranslation } from 'react-i18next'

import { Alert } from '@/shared/ui/Alert'
import { CopyButton } from '@/shared/ui/CopyButton'

import { credentialsMessage, type Translate } from './credentials'

/**
 * Shows a one-time password. The value lives only in the parent's local state and is cleared on close;
 * it is never written to the query cache, storage, URL or logs.
 */
export function TempPasswordView({
  intro,
  username,
  password,
  shopName,
  shareHeading,
}: {
  intro: string
  username: string
  password: string
  shopName: string
  /** Defaults to the shop-admin wording. */
  shareHeading?: string
}) {
  const { t } = useTranslation()
  const message = credentialsMessage(t as unknown as Translate, {
    shopName,
    username,
    password,
    loginUrl: `${window.location.origin}/login`,
  })

  return (
    <div className="flex flex-col gap-4">
      <p className="text-sm">{intro}</p>
      <dl className="grid grid-cols-[auto_1fr_auto] items-center gap-x-3 gap-y-2 rounded-xl border border-line p-3">
        <dt className="text-sm text-muted">{t('auth.username')}</dt>
        <dd className="font-mono text-base break-all">{username}</dd>
        <CopyButton text={username} />
        <dt className="text-sm text-muted">{t('auth.password')}</dt>
        <dd className="font-mono text-lg font-semibold tracking-wider break-all" data-testid="temp-password">
          {password}
        </dd>
        <CopyButton text={password} />
      </dl>

      <div className="flex flex-col gap-2 rounded-xl border border-brand-500/30 bg-brand-500/10 p-3">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <p className="text-sm font-medium">{shareHeading ?? t('shops.share_heading')}</p>
          <CopyButton text={message} label={t('shops.share_copy')} />
        </div>
        <pre className="font-sans text-xs whitespace-pre-wrap text-muted">{message}</pre>
      </div>

      <Alert tone="warning">{t('shops.temp_warning')}</Alert>
    </div>
  )
}

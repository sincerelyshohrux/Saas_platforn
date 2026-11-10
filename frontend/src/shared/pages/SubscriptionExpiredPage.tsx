import { useTranslation } from 'react-i18next'

import { AccountStatePage } from './AccountStatePage'

export default function SubscriptionExpiredPage() {
  const { t } = useTranslation()
  return <AccountStatePage title={t('pages.expired_title')} text={t('pages.expired_text')} />
}

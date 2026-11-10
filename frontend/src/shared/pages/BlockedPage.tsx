import { useTranslation } from 'react-i18next'

import { AccountStatePage } from './AccountStatePage'

export default function BlockedPage() {
  const { t } = useTranslation()
  return <AccountStatePage title={t('pages.blocked_title')} text={t('pages.blocked_text')} />
}

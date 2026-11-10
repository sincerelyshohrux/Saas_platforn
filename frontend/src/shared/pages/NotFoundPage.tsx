import { useTranslation } from 'react-i18next'

import { MessagePage } from './MessagePage'

export default function NotFoundPage() {
  const { t } = useTranslation()
  return <MessagePage code="404" title={t('pages.not_found_title')} text={t('pages.not_found_text')} />
}

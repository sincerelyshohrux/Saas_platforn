import { useTranslation } from 'react-i18next'

import { MessagePage } from './MessagePage'

export default function ForbiddenPage() {
  const { t } = useTranslation()
  return <MessagePage code="403" title={t('pages.forbidden_title')} text={t('pages.forbidden_text')} />
}

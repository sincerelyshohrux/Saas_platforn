import { isRouteErrorResponse, useRouteError } from 'react-router'
import { useTranslation } from 'react-i18next'

import { MessagePage } from './MessagePage'
import NotFoundPage from './NotFoundPage'

export default function RouteErrorPage() {
  const error = useRouteError()
  const { t } = useTranslation()
  if (isRouteErrorResponse(error) && error.status === 404) return <NotFoundPage />
  return (
    <MessagePage
      title={t('pages.error_title')}
      text={t('pages.error_text')}
      action={
        <button
          type="button"
          onClick={() => window.location.reload()}
          className="text-sm font-medium text-brand-600 hover:underline dark:text-brand-100"
        >
          {t('common.retry')}
        </button>
      }
    />
  )
}

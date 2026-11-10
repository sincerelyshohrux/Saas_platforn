import type { ReactNode } from 'react'
import { Link } from 'react-router'
import { useTranslation } from 'react-i18next'

import { Backdrop } from '@/shared/ui/Backdrop'

export function MessagePage({
  code,
  title,
  text,
  action,
}: {
  code?: string
  title: string
  text: string
  action?: ReactNode
}) {
  const { t } = useTranslation()
  return (
    <main className="flex min-h-dvh flex-col items-center justify-center gap-3 px-4 text-center">
      <Backdrop />
      {code && <p className="text-5xl font-bold text-brand-600 dark:text-brand-300">{code}</p>}
      <h1 className="text-xl font-semibold">{title}</h1>
      <p className="max-w-md text-sm text-muted">{text}</p>
      <div className="mt-2">
        {action ?? (
          <Link to="/" className="text-sm font-medium text-brand-600 hover:underline dark:text-brand-100">
            {t('common.back_home')}
          </Link>
        )}
      </div>
    </main>
  )
}

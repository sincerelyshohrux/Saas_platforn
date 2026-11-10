import { useTranslation } from 'react-i18next'

import { useLogout } from '@/features/auth/hooks'
import { useAuthStore } from '@/features/auth/store'

import { MessagePage } from './MessagePage'

/** Blocked / expired pages: signed-in users get a logout button instead of "back home" (home redirects here). */
export function AccountStatePage({ title, text }: { title: string; text: string }) {
  const { t } = useTranslation()
  const signedIn = useAuthStore((state) => state.status === 'authenticated')
  const logout = useLogout()
  return (
    <MessagePage
      title={title}
      text={text}
      action={
        signedIn ? (
          <button
            type="button"
            onClick={() => void logout()}
            className="text-sm font-medium text-brand-600 hover:underline dark:text-brand-100"
          >
            {t('common.logout')}
          </button>
        ) : undefined
      }
    />
  )
}

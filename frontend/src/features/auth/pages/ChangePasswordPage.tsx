import { useTranslation } from 'react-i18next'
import { useNavigate } from 'react-router'

import { homePathFor } from '@/app/homePath'
import { Backdrop } from '@/shared/ui/Backdrop'
import { Button } from '@/shared/ui/Button'
import { LanguageSwitcher } from '@/shared/ui/LanguageSwitcher'

import { ChangePasswordForm } from '../components/ChangePasswordForm'
import { useLogout } from '../hooks'
import { useAuthStore } from '../store'

/** Forced first-login password change (temporary password → own strong password). */
export default function ChangePasswordPage() {
  const { t } = useTranslation()
  const navigate = useNavigate()
  const logout = useLogout()
  const user = useAuthStore((state) => state.user)

  return (
    <main className="flex min-h-dvh flex-col items-center justify-center px-4 py-10">
      <Backdrop />
      <div className="absolute top-4 right-4">
        <LanguageSwitcher />
      </div>
      <div className="card w-full max-w-md p-6">
        <h1 className="text-xl font-semibold">{t('auth.change_title')}</h1>
        {user?.must_change_password && (
          <p className="mt-1 text-sm text-muted">{t('auth.change_subtitle_forced')}</p>
        )}
        <div className="mt-6">
          <ChangePasswordForm
            onDone={() => {
              const role = useAuthStore.getState().user?.role
              void navigate(role ? homePathFor(role) : '/', { replace: true })
            }}
          />
        </div>
        <Button variant="ghost" className="mt-3 w-full" onClick={() => void logout()}>
          {t('common.logout')}
        </Button>
      </div>
    </main>
  )
}

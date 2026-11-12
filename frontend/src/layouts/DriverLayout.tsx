import { useTranslation } from 'react-i18next'

import { useLocationPing } from '@/features/agents/locationPing'
import { useAuthStore } from '@/features/auth/store'
import { IconSettings, IconTruck } from '@/shared/ui/icons'

import { AppShell, type NavSection } from './AppShell'

/** Driver app: today's trips and settings only. Location is shared while the app is open. */
export default function DriverLayout() {
  const { t } = useTranslation()
  const user = useAuthStore((state) => state.user)
  useLocationPing(user?.role === 'DRIVER')
  const sections: NavSection[] = [
    {
      title: t('nav.section_delivery'),
      items: [{ to: '/driver', label: t('nav.driver_trips'), icon: <IconTruck />, end: true }],
    },
    {
      title: t('nav.section_account'),
      items: [{ to: '/driver/settings', label: t('nav.settings'), icon: <IconSettings /> }],
    },
  ]
  return (
    <AppShell
      sections={sections}
      title={user?.shop_name ?? t('app.name')}
      subtitle={user ? t(`roles.${user.role}`) : ''}
    />
  )
}

import { useTranslation } from 'react-i18next'

import { IconDashboard, IconHistory, IconSettings, IconStore, IconWallet } from '@/shared/ui/icons'

import { AppShell, type NavSection } from './AppShell'

export default function AdminLayout() {
  const { t } = useTranslation()
  const sections: NavSection[] = [
    {
      title: t('nav.section_platform'),
      items: [
        { to: '/admin', label: t('nav.home'), icon: <IconDashboard />, end: true },
        { to: '/admin/shops', label: t('nav.shops'), icon: <IconStore /> },
        { to: '/admin/pricing', label: t('nav.pricing'), icon: <IconWallet /> },
        { to: '/admin/audit', label: t('nav.audit'), icon: <IconHistory /> },
      ],
    },
    {
      title: t('nav.section_account'),
      items: [{ to: '/admin/settings', label: t('nav.settings'), icon: <IconSettings /> }],
    },
  ]
  return <AppShell sections={sections} title={t('app.name')} subtitle={t('nav.owner_panel')} />
}

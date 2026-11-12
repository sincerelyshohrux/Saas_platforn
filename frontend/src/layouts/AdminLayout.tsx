import { useQuery } from '@tanstack/react-query'
import { useTranslation } from 'react-i18next'

import { billingKeys, listPaymentRequests } from '@/features/billing/api'

import { IconDashboard, IconGift, IconHistory, IconSettings, IconStore, IconWallet } from '@/shared/ui/icons'

import { AppShell, type NavSection } from './AppShell'

export default function AdminLayout() {
  const { t } = useTranslation()
  // Receipts waiting for review: shown as a badge so the owner notices without opening the page.
  const queue = useQuery({
    queryKey: billingKeys.queue('submitted', 1),
    queryFn: () => listPaymentRequests('submitted', 1),
    refetchInterval: 60_000,
  })
  const sections: NavSection[] = [
    {
      title: t('nav.section_platform'),
      items: [
        { to: '/admin', label: t('nav.home'), icon: <IconDashboard />, end: true },
        { to: '/admin/shops', label: t('nav.shops'), icon: <IconStore /> },
        { to: '/admin/payments', label: t('nav.payments'), icon: <IconGift />, badge: queue.data?.count },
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

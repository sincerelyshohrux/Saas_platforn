import { useTranslation } from 'react-i18next'

import { useAuthStore } from '@/features/auth/store'
import {
  IconBox,
  IconDashboard,
  IconGift,
  IconHistory,
  IconLayers,
  IconSettings,
  IconUsers,
  IconWallet,
} from '@/shared/ui/icons'

import { AppShell, ReadOnlyBanner, type NavSection } from './AppShell'

export default function ShopLayout() {
  const { t } = useTranslation()
  const user = useAuthStore((state) => state.user)
  const isAdmin = user?.role === 'SHOP_ADMIN'
  const sections: NavSection[] = [
    {
      title: t('nav.section_shop'),
      items: [
        { to: '/shop', label: t('nav.home'), icon: <IconDashboard />, end: true },
        { to: '/shop/products', label: t('nav.products'), icon: <IconBox /> },
      ],
    },
    {
      title: t('nav.section_sales'),
      items: [
        { to: '/shop/orders', label: t('nav.orders'), icon: <IconLayers /> },
        { to: '/shop/customers', label: t('nav.customers'), icon: <IconUsers /> },
        ...(isAdmin
          ? [
              { to: '/shop/debts', label: t('nav.debts'), icon: <IconWallet /> },
              { to: '/shop/bonuses', label: t('nav.bonuses'), icon: <IconGift /> },
            ]
          : []),
      ],
    },
    ...(isAdmin
      ? [
          {
            title: t('nav.section_warehouse'),
            items: [{ to: '/shop/stock', label: t('nav.stock'), icon: <IconHistory /> }],
          },
        ]
      : []),
    {
      title: t('nav.section_account'),
      items: [{ to: '/shop/settings', label: t('nav.settings'), icon: <IconSettings /> }],
    },
  ]
  return (
    <AppShell
      sections={sections}
      title={user?.shop_name ?? t('app.name')}
      subtitle={user ? t(`roles.${user.role}`) : ''}
      banner={user?.subscription_read_only ? <ReadOnlyBanner /> : undefined}
    />
  )
}

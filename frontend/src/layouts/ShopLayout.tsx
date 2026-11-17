import { useEffect } from 'react'
import { useTranslation } from 'react-i18next'
import { useLocation } from 'react-router'

import { useAuthStore } from '@/features/auth/store'
import { useLocationPing } from '@/features/agents/locationPing'
import { useOfflineSync } from '@/features/orders/offlineSync'
import { OrderToasts } from '@/features/realtime/OrderToasts'
import { useRealtimeStore } from '@/features/realtime/store'
import { useShopEvents } from '@/features/realtime/useShopEvents'
import {
  IconBox,
  IconChart,
  IconDashboard,
  IconGift,
  IconHistory,
  IconLayers,
  IconPin,
  IconTruck,
  IconSettings,
  IconSparkle,
  IconUsers,
  IconWallet,
} from '@/shared/ui/icons'

import { AppShell, ReadOnlyBanner, type NavSection } from './AppShell'

export default function ShopLayout() {
  const { t } = useTranslation()
  const user = useAuthStore((state) => state.user)
  const isAdmin = user?.role === 'SHOP_ADMIN'
  const isAgent = user?.role === 'AGENT'
  useLocationPing(isAgent)
  useOfflineSync(isAgent)
  useShopEvents(isAdmin)
  const unseen = useRealtimeStore((state) => state.unseen)
  const onOrders = useLocation().pathname.startsWith('/shop/orders')
  useEffect(() => {
    if (onOrders && unseen > 0) useRealtimeStore.getState().markSeen()
  }, [onOrders, unseen])
  const sections: NavSection[] = [
    {
      title: t('nav.section_shop'),
      items: [
        { to: '/shop', label: t('nav.home'), icon: <IconDashboard />, end: true },
        ...(isAdmin
          ? [
              { to: '/shop/analytics', label: t('nav.analytics'), icon: <IconChart /> },
              { to: '/shop/assistant', label: t('nav.assistant'), icon: <IconSparkle /> },
            ]
          : []),
        { to: '/shop/products', label: t('nav.products'), icon: <IconBox /> },
      ],
    },
    {
      title: t('nav.section_sales'),
      items: [
        {
          to: '/shop/orders',
          label: t('nav.orders'),
          icon: <IconLayers />,
          badge: isAdmin && !onOrders ? unseen : undefined,
        },
        { to: '/shop/customers', label: t('nav.customers'), icon: <IconUsers /> },
        { to: '/shop/my-trips', label: t('nav.my_trips'), icon: <IconTruck /> },
        ...(isAdmin
          ? [
              { to: '/shop/debts', label: t('nav.debts'), icon: <IconWallet /> },
              { to: '/shop/bonuses', label: t('nav.bonuses'), icon: <IconGift /> },
              { to: '/shop/agents', label: t('nav.agents'), icon: <IconPin /> },
              { to: '/shop/delivery', label: t('nav.delivery'), icon: <IconTruck /> },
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
    <>
      <AppShell
        sections={sections}
        title={user?.shop_name ?? t('app.name')}
        subtitle={user ? t(`roles.${user.role}`) : ''}
        banner={user?.subscription_read_only ? <ReadOnlyBanner /> : undefined}
      />
      {isAdmin && <OrderToasts />}
    </>
  )
}

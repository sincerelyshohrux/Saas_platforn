import { useQuery } from '@tanstack/react-query'
import { useEffect } from 'react'
import { useTranslation } from 'react-i18next'

import { toApiError } from '@/shared/api/errors'
import { errorMessage } from '@/shared/i18n'
import { cn } from '@/shared/ui/cn'
import { IconBox, IconLayers, IconStore, IconWallet } from '@/shared/ui/icons'
import { Spinner } from '@/shared/ui/Spinner'

import { authenticate } from './api'
import { useCart } from './cart'
import { useNav, type Tab } from './nav'
import { CartPage } from './pages/Cart'
import { CatalogPage } from './pages/Catalog'
import { CheckoutPage } from './pages/Checkout'
import { MePage } from './pages/Me'
import { OrderDetailPage, OrdersPage } from './pages/Orders'
import { webApp } from './telegram'
import { useBackButton } from './useBackButton'

function TabBar() {
  const { t } = useTranslation()
  const { tab, screen, go } = useNav()
  const count = useCart((state) => Object.keys(state.items).length)
  const tabs: Array<{ id: Tab; label: string; icon: React.ReactNode; badge?: number }> = [
    { id: 'catalog', label: t('tma.tab_catalog'), icon: <IconBox size={20} /> },
    { id: 'cart', label: t('tma.tab_cart'), icon: <IconStore size={20} />, badge: count },
    { id: 'orders', label: t('tma.tab_orders'), icon: <IconLayers size={20} /> },
    { id: 'me', label: t('tma.tab_me'), icon: <IconWallet size={20} /> },
  ]
  return (
    <nav className="fixed inset-x-0 bottom-0 z-20 border-t border-line bg-surface/95 pb-[env(safe-area-inset-bottom)] backdrop-blur">
      <div className="mx-auto grid max-w-xl grid-cols-4">
        {tabs.map((item) => {
          const active = screen.name === 'tab' && tab === item.id
          return (
            <button
              key={item.id}
              type="button"
              aria-current={active ? 'page' : undefined}
              onClick={() => go(item.id)}
              className={cn(
                'relative flex h-14 flex-col items-center justify-center gap-0.5 text-[11px]',
                active ? 'text-brand-500' : 'text-faint',
              )}
            >
              {item.icon}
              {item.label}
              {item.badge ? (
                <span className="absolute top-1.5 left-1/2 ml-2 min-w-4 rounded-full bg-brand-500 px-1 text-[10px] leading-4 font-semibold text-white">
                  {item.badge}
                </span>
              ) : null}
            </button>
          )
        })}
      </div>
    </nav>
  )
}

function FullScreen({ children }: { children: React.ReactNode }) {
  return (
    <div className="flex min-h-dvh flex-col items-center justify-center gap-3 px-6 text-center">
      {children}
    </div>
  )
}

export function App() {
  const { t } = useTranslation()
  const session = useQuery({
    queryKey: ['tma', 'session'],
    queryFn: authenticate,
    staleTime: Infinity,
    retry: false,
  })
  const { tab, screen, back } = useNav()
  useBackButton(screen.name === 'tab' ? null : back)

  useEffect(() => {
    window.scrollTo(0, 0)
  }, [tab, screen])

  if (session.isPending) {
    return (
      <FullScreen>
        <Spinner />
      </FullScreen>
    )
  }
  if (session.isError) {
    const error = toApiError(session.error)
    const outside = !webApp()
    return (
      <FullScreen>
        <IconStore size={40} />
        <p className="text-lg font-semibold">{t('app.name')}</p>
        <p className="max-w-sm text-sm text-muted">
          {outside ? t('tma.open_in_telegram') : errorMessage(error.code, error.message)}
        </p>
      </FullScreen>
    )
  }

  const data = session.data
  return (
    <div className="mx-auto min-h-dvh max-w-xl px-4 pt-3 pb-24">
      {screen.name === 'tab' && (
        <header className="mb-3 flex items-center justify-between gap-3">
          <div className="min-w-0">
            <p className="truncate text-base font-semibold">{data.shop.name}</p>
            <p className="truncate text-xs text-faint">{data.customer.name}</p>
          </div>
        </header>
      )}
      {screen.name === 'checkout' ? (
        <CheckoutPage session={data} />
      ) : screen.name === 'order' ? (
        <OrderDetailPage id={screen.id} justPlaced={screen.justPlaced} />
      ) : tab === 'catalog' ? (
        <CatalogPage />
      ) : tab === 'cart' ? (
        <CartPage />
      ) : tab === 'orders' ? (
        <OrdersPage />
      ) : (
        <MePage session={data} />
      )}
      {screen.name !== 'tab' && !webApp() && (
        <button type="button" className="mt-4 text-sm text-brand-500" onClick={back}>
          ← {t('tma.back')}
        </button>
      )}
      <TabBar />
    </div>
  )
}

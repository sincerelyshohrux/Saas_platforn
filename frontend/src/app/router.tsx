import { createBrowserRouter } from 'react-router'

import NotFoundPage from '@/shared/pages/NotFoundPage'
import RouteErrorPage from '@/shared/pages/RouteErrorPage'
import { FullPageSpinner } from '@/shared/ui/Spinner'

import { AnonymousOnly, RequireAuth, RequireRole, RootRedirect } from './guards'

/** Every page is a lazy route (code splitting). */
export const router = createBrowserRouter([
  {
    path: '/',
    errorElement: <RouteErrorPage />,
    // Shown while the first lazy route chunk loads.
    hydrateFallbackElement: <FullPageSpinner />,
    children: [
      { index: true, element: <RootRedirect /> },
      {
        path: 'login',
        lazy: async () => {
          const { default: LoginPage } = await import('@/features/auth/pages/LoginPage')
          return {
            element: (
              <AnonymousOnly>
                <LoginPage />
              </AnonymousOnly>
            ),
          }
        },
      },
      {
        path: 'change-password',
        lazy: async () => {
          const { default: ChangePasswordPage } = await import('@/features/auth/pages/ChangePasswordPage')
          return {
            element: (
              <RequireAuth>
                <ChangePasswordPage />
              </RequireAuth>
            ),
          }
        },
      },
      {
        path: 'admin',
        lazy: async () => {
          const { default: AdminLayout } = await import('@/layouts/AdminLayout')
          return {
            element: (
              <RequireAuth>
                <RequireRole roles={['SUPER_ADMIN']}>
                  <AdminLayout />
                </RequireRole>
              </RequireAuth>
            ),
          }
        },
        children: [
          {
            index: true,
            lazy: async () => ({ Component: (await import('@/features/admin/pages/AdminHomePage')).default }),
          },
          {
            path: 'shops',
            lazy: async () => ({ Component: (await import('@/features/admin/pages/ShopsPage')).default }),
          },
          {
            path: 'audit',
            lazy: async () => ({ Component: (await import('@/features/admin/pages/AuditLogPage')).default }),
          },
          {
            path: 'pricing',
            lazy: async () => ({ Component: (await import('@/features/admin/pages/PricingPage')).default }),
          },
          {
            path: 'settings',
            lazy: async () => ({
              Component: (await import('@/features/settings/pages/SettingsPage')).default,
            }),
          },
        ],
      },
      {
        path: 'shop',
        lazy: async () => {
          const { default: ShopLayout } = await import('@/layouts/ShopLayout')
          return {
            element: (
              <RequireAuth>
                <RequireRole roles={['SHOP_ADMIN', 'AGENT']}>
                  <ShopLayout />
                </RequireRole>
              </RequireAuth>
            ),
          }
        },
        children: [
          {
            index: true,
            lazy: async () => ({ Component: (await import('@/features/shop/pages/ShopHomePage')).default }),
          },
          {
            path: 'settings',
            lazy: async () => ({
              Component: (await import('@/features/settings/pages/SettingsPage')).default,
            }),
          },
          {
            path: 'products',
            lazy: async () => ({
              Component: (await import('@/features/products/pages/ProductsPage')).default,
            }),
          },
          {
            path: 'agents',
            lazy: async () => {
              const { default: AgentsPage } = await import('@/features/agents/pages/AgentsPage')
              return {
                element: (
                  <RequireRole roles={['SHOP_ADMIN']}>
                    <AgentsPage />
                  </RequireRole>
                ),
              }
            },
          },
          {
            path: 'analytics',
            lazy: async () => {
              const { default: AnalyticsPage } = await import('@/features/analytics/pages/AnalyticsPage')
              return {
                element: (
                  <RequireRole roles={['SHOP_ADMIN']}>
                    <AnalyticsPage />
                  </RequireRole>
                ),
              }
            },
          },
          {
            path: 'orders',
            lazy: async () => ({
              Component: (await import('@/features/orders/pages/OrdersPage')).default,
            }),
          },
          {
            path: 'orders/new',
            lazy: async () => ({
              Component: (await import('@/features/orders/pages/OrderFormPage')).default,
            }),
          },
          {
            path: 'orders/:orderId/edit',
            lazy: async () => ({
              Component: (await import('@/features/orders/pages/OrderFormPage')).default,
            }),
          },
          {
            path: 'customers',
            lazy: async () => ({
              Component: (await import('@/features/customers/pages/CustomersPage')).default,
            }),
          },
          {
            path: 'customers/:customerId',
            lazy: async () => ({
              Component: (await import('@/features/customers/pages/CustomerDetailPage')).default,
            }),
          },
          {
            path: 'debts',
            lazy: async () => {
              const { default: DebtsPage } = await import('@/features/customers/pages/DebtsPage')
              return {
                element: (
                  <RequireRole roles={['SHOP_ADMIN']}>
                    <DebtsPage />
                  </RequireRole>
                ),
              }
            },
          },
          {
            path: 'bonuses',
            lazy: async () => {
              const { default: BonusesPage } = await import('@/features/bonuses/pages/BonusesPage')
              return {
                element: (
                  <RequireRole roles={['SHOP_ADMIN']}>
                    <BonusesPage />
                  </RequireRole>
                ),
              }
            },
          },
          {
            path: 'stock',
            lazy: async () => {
              const { default: StockMovementsPage } =
                await import('@/features/stock/pages/StockMovementsPage')
              return {
                element: (
                  <RequireRole roles={['SHOP_ADMIN']}>
                    <StockMovementsPage />
                  </RequireRole>
                ),
              }
            },
          },
        ],
      },
      {
        path: 'status',
        lazy: async () => ({ Component: (await import('@/shared/pages/SystemStatusPage')).default }),
      },
      {
        path: '403',
        lazy: async () => ({ Component: (await import('@/shared/pages/ForbiddenPage')).default }),
      },
      {
        path: 'blocked',
        lazy: async () => ({ Component: (await import('@/shared/pages/BlockedPage')).default }),
      },
      {
        path: 'subscription-expired',
        lazy: async () => ({ Component: (await import('@/shared/pages/SubscriptionExpiredPage')).default }),
      },
      // Static: RouteErrorPage already bundles NotFoundPage, so a lazy chunk would be ineffective.
      { path: '*', element: <NotFoundPage /> },
    ],
  },
])

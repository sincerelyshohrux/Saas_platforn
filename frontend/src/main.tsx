import './index.css'

import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import { RouterProvider } from 'react-router'

import { Providers } from '@/app/providers'
import { router } from '@/app/router'
import { bootstrapSession } from '@/features/auth/bootstrap'
import { i18nReady } from '@/shared/i18n'

const root = createRoot(document.getElementById('root')!)

// Restore the session (refresh cookie) and load the UI language before any route renders.
void Promise.all([bootstrapSession(), i18nReady]).finally(() => {
  root.render(
    <StrictMode>
      <Providers>
        <RouterProvider router={router} />
      </Providers>
    </StrictMode>,
  )
})

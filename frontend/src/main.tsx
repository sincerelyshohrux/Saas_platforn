import './index.css'

import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import { RouterProvider } from 'react-router'

import { Providers } from '@/app/providers'
import { router } from '@/app/router'
import { bootstrapSession } from '@/features/auth/bootstrap'

const root = createRoot(document.getElementById('root')!)

// Restore the session (refresh cookie) before any route renders.
void bootstrapSession().finally(() => {
  root.render(
    <StrictMode>
      <Providers>
        <RouterProvider router={router} />
      </Providers>
    </StrictMode>,
  )
})

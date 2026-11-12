import { fileURLToPath, URL } from 'node:url'

import tailwindcss from '@tailwindcss/vite'
import react from '@vitejs/plugin-react'
import { defineConfig, loadEnv } from 'vite'

export default defineConfig(({ mode }) => {
  const env = loadEnv(mode, process.cwd(), '')
  const backend = env.VITE_BACKEND_ORIGIN || 'http://localhost:8000'

  return {
    build: {
      rollupOptions: {
        // Two apps: the dashboard (index.html) and the Telegram Mini App (tma.html).
        input: {
          main: fileURLToPath(new URL('./index.html', import.meta.url)),
          tma: fileURLToPath(new URL('./tma.html', import.meta.url)),
        },
      },
    },
    plugins: [react(), tailwindcss()],
    resolve: {
      alias: { '@': fileURLToPath(new URL('./src', import.meta.url)) },
    },
    server: {
      port: 5173,
      strictPort: true,
      // Same-origin in dev: the browser talks to :5173 only, so the httpOnly refresh cookie just works.
      proxy: {
        '/api': { target: backend, changeOrigin: false },
        // Uploaded product images (served by Django in dev; S3/MinIO in production).
        '/media': { target: backend, changeOrigin: false },
        // Shop admin live feed (Django Channels; runserver serves ASGI through daphne in dev).
        '/ws': { target: backend.replace(/^http/, 'ws'), ws: true, changeOrigin: false },
      },
      // Telegram Mini App testing through an https tunnel (ngrok).
      allowedHosts: ['.ngrok-free.app', '.ngrok-free.dev', '.ngrok.app'],
    },
  }
})

import axios, { type AxiosError, type InternalAxiosRequestConfig } from 'axios'

import { useAuthStore } from '@/features/auth/store'
import i18n from '@/shared/i18n'

export const API_BASE_URL = import.meta.env.VITE_API_URL ?? '/api/v1'

const commonConfig = {
  baseURL: API_BASE_URL,
  withCredentials: true,
  headers: { 'X-Requested-With': 'XMLHttpRequest' },
  timeout: 30_000,
}

/** Main API client: adds the in-memory access token and refreshes it once on 401. */
export const api = axios.create(commonConfig)

/** Bare client for the refresh call itself (no interceptors → no recursion). */
const refreshClient = axios.create(commonConfig)

let refreshInFlight: Promise<string> | null = null

/** Single-flight refresh: concurrent 401s share one /auth/refresh/ request. */
export function refreshAccessToken(): Promise<string> {
  refreshInFlight ??= refreshClient
    .post<{ access: string }>('/auth/refresh/')
    .then((response) => {
      useAuthStore.getState().setAccessToken(response.data.access)
      return response.data.access
    })
    .finally(() => {
      refreshInFlight = null
    })
  return refreshInFlight
}

const NO_REFRESH_PATHS = ['/auth/login/', '/auth/refresh/', '/auth/logout/']

api.interceptors.request.use((config) => {
  const token = useAuthStore.getState().accessToken
  if (token) config.headers.set('Authorization', `Bearer ${token}`)
  // Server-side messages (validation, DRF defaults) follow the UI language.
  config.headers.set('Accept-Language', i18n.language)
  return config
})

type RetriableConfig = InternalAxiosRequestConfig & { _retried?: boolean }

/** 403 codes that describe the account state; the route guards react to the patched user. */
function applyAccountStateError(error: AxiosError): void {
  const code = (error.response?.data as { code?: unknown } | undefined)?.code
  const { patchUser } = useAuthStore.getState()
  if (code === 'password_change_required') patchUser({ must_change_password: true })
  else if (code === 'shop_blocked') patchUser({ shop_is_active: false })
  else if (code === 'subscription_expired') patchUser({ subscription_expired: true })
}

api.interceptors.response.use(
  (response) => response,
  async (error: AxiosError) => {
    const config = error.config as RetriableConfig | undefined
    const status = error.response?.status
    const url = config?.url ?? ''

    if (status === 403) applyAccountStateError(error)

    if (status !== 401 || !config || config._retried || NO_REFRESH_PATHS.some((p) => url.endsWith(p))) {
      throw error
    }
    config._retried = true
    try {
      const token = await refreshAccessToken()
      config.headers.set('Authorization', `Bearer ${token}`)
      return await api.request(config)
    } catch {
      useAuthStore.getState().clear()
      throw error
    }
  },
)

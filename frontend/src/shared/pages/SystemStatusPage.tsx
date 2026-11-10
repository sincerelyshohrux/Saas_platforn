import { useQuery } from '@tanstack/react-query'
import { useTranslation } from 'react-i18next'

import { api } from '@/shared/api/client'
import { toApiError } from '@/shared/api/errors'
import type { HealthStatus } from '@/shared/api/types'
import { Badge } from '@/shared/ui/Badge'
import { Button } from '@/shared/ui/Button'
import { Skeleton } from '@/shared/ui/Skeleton'
import { ThemeToggle } from '@/shared/ui/ThemeToggle'

async function fetchHealth(): Promise<HealthStatus> {
  try {
    const { data } = await api.get<HealthStatus>('/health/')
    return data
  } catch (error) {
    // 503 still carries a health body describing which dependency is down.
    const apiError = toApiError(error)
    if (apiError.status === 503) {
      return { status: 'degraded', db: false, cache: false }
    }
    throw apiError
  }
}

function Row({ label, ok }: { label: string; ok: boolean }) {
  const { t } = useTranslation()
  return (
    <li className="flex items-center justify-between py-3">
      <span className="text-sm">{label}</span>
      <Badge tone={ok ? 'success' : 'danger'}>{ok ? t('status.ok') : t('status.down')}</Badge>
    </li>
  )
}

export default function SystemStatusPage() {
  const { t } = useTranslation()
  const health = useQuery({ queryKey: ['health'], queryFn: fetchHealth, retry: false })

  return (
    <main className="mx-auto flex min-h-dvh max-w-xl flex-col gap-6 px-4 py-10">
      <header className="flex items-start justify-between gap-4">
        <div>
          <p className="text-sm font-semibold text-brand-600 dark:text-brand-300">{t('app.name')}</p>
          <h1 className="text-2xl font-semibold tracking-tight sm:text-3xl">{t('status.title')}</h1>
          <p className="text-sm text-muted">{t('status.subtitle')}</p>
        </div>
        <ThemeToggle />
      </header>

      <section className="card px-5">
        {health.isPending ? (
          <div className="flex flex-col gap-3 py-4">
            <Skeleton className="h-6" />
            <Skeleton className="h-6" />
            <Skeleton className="h-6" />
          </div>
        ) : health.isError ? (
          <div className="flex flex-col items-start gap-3 py-4">
            <p className="text-sm text-red-600 dark:text-red-400">{t('status.unreachable')}</p>
            <Button variant="secondary" size="sm" onClick={() => void health.refetch()}>
              {t('common.retry')}
            </Button>
          </div>
        ) : (
          <ul className="divide-y divide-line">
            <Row label={t('status.api')} ok />
            <Row label={t('status.database')} ok={health.data.db} />
            <Row label={t('status.cache')} ok={health.data.cache} />
          </ul>
        )}
      </section>

      <p className="text-xs text-muted">{t('status.phase_note')}</p>
    </main>
  )
}

import { useState } from 'react'
import { useTranslation } from 'react-i18next'

import { Alert } from '@/shared/ui/Alert'
import { Badge } from '@/shared/ui/Badge'
import { Button } from '@/shared/ui/Button'
import { EmptyState } from '@/shared/ui/EmptyState'
import { IconHistory } from '@/shared/ui/icons'
import { Input } from '@/shared/ui/Input'
import { PageHeader } from '@/shared/ui/PageHeader'
import { Select } from '@/shared/ui/Select'
import { Skeleton } from '@/shared/ui/Skeleton'
import { formatDateTime } from '@/shared/utils/date'

import { useAuditLogs } from '../hooks'
import type { AuditEntry } from '../types'

const FAMILIES = [
  'shop',
  'auth',
  'product',
  'stock',
  'order',
  'debt',
  'bonus_rule',
  'category',
  'platform',
] as const

function changes(entry: AuditEntry): string {
  const keys = new Set([...Object.keys(entry.old ?? {}), ...Object.keys(entry.new ?? {})])
  return [...keys]
    .slice(0, 6)
    .map((key) => {
      const before = entry.old?.[key]
      const after = entry.new?.[key]
      const show = (value: unknown) => (typeof value === 'object' ? JSON.stringify(value) : String(value))
      return before !== undefined && after !== undefined
        ? `${key}: ${show(before)} → ${show(after)}`
        : `${key}: ${show(after ?? before)}`
    })
    .join(' · ')
}

/** Super admin: who did what and when, across the platform (cursor pagination, newest first). */
export default function AuditLogPage() {
  const { t } = useTranslation()
  const [family, setFamily] = useState('')
  const [dateFrom, setDateFrom] = useState('')
  const [dateTo, setDateTo] = useState('')
  const query = useAuditLogs({
    action: family || undefined,
    date_from: dateFrom || undefined,
    date_to: dateTo || undefined,
  })
  const rows = query.data?.pages.flatMap((page) => page.results) ?? []

  return (
    <div className="flex flex-col gap-6">
      <PageHeader title={t('audit.title')} subtitle={t('audit.subtitle')} />
      <section className="grid gap-3 sm:grid-cols-3">
        <Select
          label={t('audit.action')}
          placeholder={t('common.all')}
          options={FAMILIES.map((family) => ({ value: `${family}.`, label: t(`audit.family_${family}`) }))}
          value={family}
          onChange={(event) => setFamily(event.target.value)}
        />
        <Input
          type="date"
          label={t('bonuses.date_from')}
          value={dateFrom}
          onChange={(e) => setDateFrom(e.target.value)}
        />
        <Input
          type="date"
          label={t('bonuses.date_to')}
          value={dateTo}
          onChange={(e) => setDateTo(e.target.value)}
        />
      </section>
      <section className="card overflow-hidden">
        {query.isError ? (
          <div className="p-4">
            <Alert tone="error">{t('common.load_error')}</Alert>
          </div>
        ) : query.isPending ? (
          <Skeleton className="m-5 h-40" />
        ) : rows.length === 0 ? (
          <EmptyState title={t('audit.empty')} icon={<IconHistory />} />
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full min-w-[860px] text-left text-sm">
              <thead className="table-head">
                <tr>
                  <th className="px-4 py-3">{t('audit.when')}</th>
                  <th className="px-4 py-3">{t('audit.who')}</th>
                  <th className="px-4 py-3">{t('audit.action')}</th>
                  <th className="px-4 py-3">{t('audit.details')}</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-line">
                {rows.map((entry) => (
                  <tr key={entry.id} className="align-top">
                    <td className="px-4 py-2 text-xs whitespace-nowrap text-muted">
                      {formatDateTime(entry.created_at)}
                      {entry.ip && <span className="block text-faint">{entry.ip}</span>}
                    </td>
                    <td className="px-4 py-2">
                      <p className="font-medium">{entry.user?.name ?? t('audit.system')}</p>
                      <p className="text-xs text-faint">{entry.shop?.name ?? t('audit.platform')}</p>
                    </td>
                    <td className="px-4 py-2">
                      <Badge tone="info">{entry.action}</Badge>
                    </td>
                    <td className="max-w-md px-4 py-2 font-mono text-xs break-words text-muted">
                      {changes(entry)}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
        {query.hasNextPage && (
          <div className="border-t border-line p-3 text-center">
            <Button
              variant="secondary"
              size="sm"
              loading={query.isFetchingNextPage}
              onClick={() => void query.fetchNextPage()}
            >
              {t('audit.more')}
            </Button>
          </div>
        )}
      </section>
    </div>
  )
}

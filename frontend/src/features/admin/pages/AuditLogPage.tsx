import { useState } from 'react'
import { useTranslation } from 'react-i18next'

import { Input } from '@/shared/ui/Input'
import { PageHeader } from '@/shared/ui/PageHeader'
import { Select } from '@/shared/ui/Select'

import { AuditFeed } from '../components/AuditFeed'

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

/** Super admin: who did what and when, across the platform (cursor pagination, newest first). */
export default function AuditLogPage() {
  const { t } = useTranslation()
  const [family, setFamily] = useState('')
  const [dateFrom, setDateFrom] = useState('')
  const [dateTo, setDateTo] = useState('')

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
      <AuditFeed
        params={{
          action: family || undefined,
          date_from: dateFrom || undefined,
          date_to: dateTo || undefined,
        }}
      />
    </div>
  )
}

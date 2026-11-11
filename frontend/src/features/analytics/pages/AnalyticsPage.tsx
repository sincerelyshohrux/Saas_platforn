import { useState } from 'react'
import { useTranslation } from 'react-i18next'

import { IconLayers, IconWallet } from '@/shared/ui/icons'
import { Input } from '@/shared/ui/Input'
import { PageHeader } from '@/shared/ui/PageHeader'
import { StatCard } from '@/shared/ui/StatCard'
import { currentMonth, todayInTashkent } from '@/shared/utils/date'
import { formatMoney } from '@/shared/utils/money'

import { monthLabel, monthRange } from '../chartData'
import {
  DailyChartPanel,
  MonthlyChartPanel,
  SourcesPanel,
  TopCustomersPanel,
  TopProductsPanel,
} from '../components/Panels'
import { useSummary } from '../hooks'

export default function AnalyticsPage() {
  const { t } = useTranslation()
  const [month, setMonth] = useState(currentMonth())
  const summary = useSummary(month)
  const data = summary.data
  const isCurrent = month === currentMonth()
  const range = monthRange(month, todayInTashkent())
  const hint = isCurrent ? t('analytics.vs_same_days') : t('analytics.vs_prev_month')

  return (
    <div className="flex flex-col gap-6">
      <PageHeader
        title={t('analytics.title')}
        subtitle={t('analytics.subtitle')}
        actions={
          <div className="w-44">
            <Input
              type="month"
              aria-label={t('analytics.month')}
              value={month}
              max={currentMonth()}
              onChange={(event) => event.target.value && setMonth(event.target.value)}
            />
          </div>
        }
      />

      <section
        className="grid grid-cols-2 gap-3 sm:gap-4 xl:grid-cols-4"
        aria-label={monthLabel(month, 'long')}
      >
        <StatCard
          label={t('analytics.revenue')}
          value={data ? formatMoney(data.revenue) : '—'}
          deltaPct={data?.revenue_change_pct}
          hint={hint}
          loading={summary.isPending}
          icon={<IconWallet size={16} />}
        />
        <StatCard
          label={t('analytics.profit')}
          value={data ? formatMoney(data.profit) : '—'}
          deltaPct={data?.profit_change_pct}
          hint={hint}
          loading={summary.isPending}
          icon={<IconWallet size={16} />}
        />
        <StatCard
          label={t('analytics.orders')}
          value={data?.orders_count ?? '—'}
          deltaPct={data?.orders_change_pct}
          hint={hint}
          loading={summary.isPending}
          icon={<IconLayers size={16} />}
        />
        <StatCard
          label={t('analytics.average_order')}
          value={data ? formatMoney(data.average_order) : '—'}
          hint={data ? t('analytics.returns_hint', { amount: formatMoney(data.returns_value) }) : undefined}
          loading={summary.isPending}
          icon={<IconWallet size={16} />}
        />
      </section>

      <DailyChartPanel
        from={range.from}
        to={range.to}
        title={t('analytics.daily_title', { month: monthLabel(month, 'long') })}
        subtitle={t('analytics.daily_subtitle')}
      />

      <div className="grid gap-4 xl:grid-cols-3">
        <div className="xl:col-span-2">
          <MonthlyChartPanel />
        </div>
        <SourcesPanel month={month} />
      </div>

      <div className="grid gap-4 xl:grid-cols-2">
        <TopProductsPanel month={month} />
        <TopCustomersPanel month={month} />
      </div>
      <p className="text-xs text-faint">{t('analytics.freshness')}</p>
    </div>
  )
}

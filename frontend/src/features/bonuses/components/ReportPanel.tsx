import { useState } from 'react'
import { useTranslation } from 'react-i18next'

import { Alert } from '@/shared/ui/Alert'
import { EmptyState } from '@/shared/ui/EmptyState'
import { IconGift } from '@/shared/ui/icons'
import { Input } from '@/shared/ui/Input'
import { Skeleton } from '@/shared/ui/Skeleton'
import { dayjs, APP_TZ, todayInTashkent } from '@/shared/utils/date'
import { formatQuantity } from '@/shared/utils/quantity'

import { useBonusReport } from '../hooks'
import { BudgetBar, RuleCondition, RuleStatusBadge } from './RuleBits'

function monthStart(): string {
  return dayjs().tz(APP_TZ).startOf('month').format('YYYY-MM-DD')
}

/** Per rule: how many times it was used and how much bonus was given in the period. */
export function ReportPanel() {
  const { t } = useTranslation()
  const [dateFrom, setDateFrom] = useState(monthStart)
  const [dateTo, setDateTo] = useState(todayInTashkent)
  const invalid = Boolean(dateFrom && dateTo && dateFrom > dateTo)
  const report = useBonusReport({ date_from: dateFrom || undefined, date_to: dateTo || undefined })
  const rows = (report.data ?? []).filter((row) => !row.is_archived || row.times_used > 0)

  return (
    <div className="flex flex-col">
      <div className="flex flex-wrap items-end gap-3 border-b border-line px-4 py-3">
        <div className="w-40">
          <Input
            type="date"
            label={t('bonuses.date_from')}
            value={dateFrom}
            max={dateTo || undefined}
            onChange={(event) => setDateFrom(event.target.value)}
          />
        </div>
        <div className="w-40">
          <Input
            type="date"
            label={t('bonuses.date_to')}
            value={dateTo}
            min={dateFrom || undefined}
            onChange={(event) => setDateTo(event.target.value)}
            error={invalid ? t('bonuses.v_window') : undefined}
          />
        </div>
      </div>
      {report.isError && !invalid ? (
        <div className="p-4">
          <Alert tone="error">{t('common.load_error')}</Alert>
        </div>
      ) : !report.isPending && rows.length === 0 ? (
        <EmptyState title={t('bonuses.report_empty')} icon={<IconGift />} />
      ) : (
        <div className="overflow-x-auto">
          <table className="w-full min-w-[720px] text-left text-sm">
            <thead className="table-head">
              <tr>
                <th scope="col" className="px-4 py-3">
                  {t('bonuses.col_rule')}
                </th>
                <th scope="col" className="px-4 py-3">
                  {t('bonuses.col_condition')}
                </th>
                <th scope="col" className="px-4 py-3 text-right">
                  {t('bonuses.col_times')}
                </th>
                <th scope="col" className="px-4 py-3 text-right">
                  {t('bonuses.col_given')}
                </th>
                <th scope="col" className="px-4 py-3">
                  {t('bonuses.col_budget')}
                </th>
                <th scope="col" className="px-4 py-3">
                  {t('bonuses.col_status')}
                </th>
              </tr>
            </thead>
            <tbody className="divide-y divide-line">
              {report.isPending
                ? Array.from({ length: 4 }, (_, row) => (
                    <tr key={row}>
                      {Array.from({ length: 6 }, (__, cell) => (
                        <td key={cell} className="px-4 py-3">
                          <Skeleton className="h-6" />
                        </td>
                      ))}
                    </tr>
                  ))
                : rows.map((row) => (
                    <tr key={row.rule_id} className="table-row">
                      <td className="px-4 py-3 font-medium">
                        {row.product_name ?? row.category_name ?? t('bonuses.scope_all')}
                      </td>
                      <td className="px-4 py-3">
                        <RuleCondition buy={row.buy_qty} bonus={row.bonus_qty} unit={undefined} />
                      </td>
                      <td className="px-4 py-3 text-right tabular-nums">{row.times_used}</td>
                      <td className="px-4 py-3 text-right font-medium tabular-nums">
                        {formatQuantity(row.bonus_given)}
                      </td>
                      <td className="px-4 py-3">
                        <BudgetBar
                          rule={{
                            budget_total: row.budget_total,
                            budget_used: row.budget_used,
                            product: null,
                          }}
                        />
                      </td>
                      <td className="px-4 py-3">
                        <RuleStatusBadge status={row.status} />
                      </td>
                    </tr>
                  ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  )
}

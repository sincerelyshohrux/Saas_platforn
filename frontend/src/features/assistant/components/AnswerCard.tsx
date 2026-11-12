import type { ReactNode } from 'react'
import { useTranslation } from 'react-i18next'
import { Link } from 'react-router'

import { formatMoney } from '@/shared/utils/money'
import { formatPhone } from '@/shared/utils/phone'
import { formatQuantity } from '@/shared/utils/quantity'

import type { Answer } from '../api'

function Change({ value }: { value: number | null }) {
  if (value === null) return null
  const up = value >= 0
  return (
    <span className={up ? 'text-emerald-600 dark:text-emerald-400' : 'text-red-600 dark:text-red-400'}>
      {up ? '▲' : '▼'} {Math.abs(value).toString().replace('.', ',')}%
    </span>
  )
}

function Figure({ label, value, extra }: { label: string; value: string; extra?: ReactNode }) {
  return (
    <div className="rounded-xl bg-subtle px-3 py-2">
      <div className="text-xs text-muted">{label}</div>
      <div className="font-semibold tabular-nums">{value}</div>
      {extra && <div className="text-xs">{extra}</div>}
    </div>
  )
}

function Rows({ children, empty }: { children: ReactNode[]; empty: string }) {
  if (children.length === 0) return <p className="text-sm text-muted">{empty}</p>
  return <ol className="divide-y divide-line">{children}</ol>
}

function Row({ index, title, sub, value }: { index: number; title: ReactNode; sub?: string; value: string }) {
  return (
    <li className="flex items-center gap-3 py-2 text-sm">
      <span className="w-5 shrink-0 text-right text-xs text-faint tabular-nums">{index + 1}</span>
      <span className="min-w-0 flex-1">
        <span className="block truncate font-medium">{title}</span>
        {sub && <span className="block truncate text-xs text-muted">{sub}</span>}
      </span>
      <span className="shrink-0 font-semibold tabular-nums">{value}</span>
    </li>
  )
}

/** Renders one tool answer. Text comes from i18n, numbers from the API — no model is involved. */
export function AnswerBody({ answer }: { answer: Answer }) {
  const { t } = useTranslation()
  const money = (value: string) => formatMoney(value, { currency: true })

  switch (answer.intent) {
    case 'sales_summary': {
      const data = answer.data
      return (
        <div className="grid grid-cols-2 gap-2 sm:grid-cols-4">
          <Figure
            label={t('assistant.revenue')}
            value={money(data.revenue)}
            extra={<Change value={data.revenue_change_pct} />}
          />
          <Figure
            label={t('assistant.profit')}
            value={money(data.profit)}
            extra={<Change value={data.profit_change_pct} />}
          />
          <Figure
            label={t('assistant.orders')}
            value={String(data.orders_count)}
            extra={<Change value={data.orders_change_pct} />}
          />
          <Figure label={t('assistant.average_order')} value={money(data.average_order)} />
        </div>
      )
    }
    case 'orders_today': {
      const data = answer.data
      const statuses = Object.entries(data.by_status).filter(([, count]) => count > 0)
      return (
        <div className="flex flex-col gap-3">
          <div className="grid grid-cols-3 gap-2">
            <Figure label={t('assistant.orders')} value={String(data.count)} />
            <Figure label={t('assistant.total')} value={money(data.total)} />
            <Figure label={t('assistant.paid')} value={money(data.paid)} />
          </div>
          {statuses.length > 0 && (
            <p className="text-sm text-muted">
              {statuses
                .map(([status, count]) => `${t(`orders.status_${status}` as 'orders.status_new')}: ${count}`)
                .join(' · ')}
            </p>
          )}
        </div>
      )
    }
    case 'top_debtors':
      return (
        <div className="flex flex-col gap-2">
          <p className="text-sm">
            {t('assistant.debt_total', { count: answer.data.count, amount: money(answer.data.total) })}
          </p>
          <Rows empty={t('assistant.no_debtors')}>
            {answer.data.items.map((row, index) => (
              <Row
                key={row.id}
                index={index}
                title={
                  <Link className="hover:underline" to={`/shop/customers/${row.id}`}>
                    {row.name}
                  </Link>
                }
                sub={row.phone ? formatPhone(row.phone) : undefined}
                value={money(row.balance)}
              />
            ))}
          </Rows>
        </div>
      )
    case 'low_stock':
      return (
        <Rows empty={t('assistant.stock_ok')}>
          {answer.data.items.map((row, index) => (
            <Row
              key={row.id}
              index={index}
              title={row.name}
              sub={`${row.code} · ${t('assistant.min_stock', { value: formatQuantity(row.min_stock, row.unit) })}`}
              value={formatQuantity(row.stock, row.unit)}
            />
          ))}
        </Rows>
      )
    case 'top_products':
      return (
        <Rows empty={t('assistant.no_sales')}>
          {answer.data.items.map((row, index) => (
            <Row
              key={row.product_id}
              index={index}
              title={row.name}
              sub={`${row.code} · ${formatQuantity(row.quantity, row.unit)}`}
              value={money(row.revenue)}
            />
          ))}
        </Rows>
      )
    case 'agent_stats':
      return (
        <Rows empty={t('assistant.no_agent_orders')}>
          {answer.data.items.map((row, index) => (
            <Row
              key={row.agent_id}
              index={index}
              title={row.name}
              sub={t('assistant.orders_count', { count: row.count })}
              value={money(row.total)}
            />
          ))}
        </Rows>
      )
    case 'customer_balance':
      return (
        <Rows empty={t('assistant.no_customers')}>
          {answer.data.items.map((row, index) => {
            const balance = Number(row.balance)
            const label =
              balance > 0
                ? t('assistant.owes')
                : balance < 0
                  ? t('assistant.advance')
                  : t('assistant.settled')
            return (
              <Row
                key={row.id}
                index={index}
                title={
                  <Link className="hover:underline" to={`/shop/customers/${row.id}`}>
                    {row.name}
                  </Link>
                }
                sub={[row.phone ? formatPhone(row.phone) : '', label].filter(Boolean).join(' · ')}
                value={money(row.balance.replace(/^-/, ''))}
              />
            )
          })}
        </Rows>
      )
  }
}

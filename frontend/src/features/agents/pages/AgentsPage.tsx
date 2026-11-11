import { useState } from 'react'
import { useTranslation } from 'react-i18next'

import { monthLabel } from '@/features/analytics/chartData'
import { useAuthStore } from '@/features/auth/store'
import { toApiError } from '@/shared/api/errors'
import { useDebounce } from '@/shared/hooks/useDebounce'
import { errorMessage } from '@/shared/i18n'
import { Alert } from '@/shared/ui/Alert'
import { Badge } from '@/shared/ui/Badge'
import { Button } from '@/shared/ui/Button'
import { BarChart } from '@/shared/ui/charts/BarChart'
import { ConfirmDialog } from '@/shared/ui/ConfirmDialog'
import { EmptyState } from '@/shared/ui/EmptyState'
import { IconPlus, IconUsers } from '@/shared/ui/icons'
import { Input } from '@/shared/ui/Input'
import { PageHeader } from '@/shared/ui/PageHeader'
import { Pagination } from '@/shared/ui/Pagination'
import { Segmented } from '@/shared/ui/Segmented'
import { Select } from '@/shared/ui/Select'
import { Skeleton } from '@/shared/ui/Skeleton'
import { StatCard } from '@/shared/ui/StatCard'
import { currentMonth, formatDateTime, todayInTashkent } from '@/shared/utils/date'
import { formatCompact, formatMoney } from '@/shared/utils/money'
import { formatPhone } from '@/shared/utils/phone'

import { AgentFormModal, AgentResetModal } from '../components/AgentModals'
import { AgentsMap } from '../components/AgentsMap'
import {
  useActiveAgents,
  useAgents,
  useAgentStats,
  useLiveLocations,
  useRoute,
  useToggleAgent,
} from '../hooks'
import type { Agent } from '../types'

const PAGE_SIZE = 25
type Tab = 'list' | 'stats' | 'map'

export default function AgentsPage() {
  const { t } = useTranslation()
  const readOnly = useAuthStore((state) => Boolean(state.user?.subscription_read_only))
  const [tab, setTab] = useState<Tab>('list')
  const [form, setForm] = useState<{ agent: Agent | null } | null>(null)
  const active = useActiveAgents()
  const rows = active.data ?? []
  const online = rows.filter((row) => row.online).length
  const ordersToday = rows.reduce((sum, row) => sum + row.orders_today, 0)

  return (
    <div className="flex flex-col gap-6">
      <PageHeader
        title={t('agents.title')}
        subtitle={t('agents.subtitle')}
        actions={
          !readOnly && (
            <Button onClick={() => setForm({ agent: null })}>
              <IconPlus size={16} />
              {t('agents.new')}
            </Button>
          )
        }
      />

      <section className="grid grid-cols-2 gap-3 sm:grid-cols-3 sm:gap-4">
        <StatCard
          label={t('agents.kpi_active')}
          value={active.data ? rows.length : '—'}
          loading={active.isPending}
          icon={<IconUsers size={16} />}
        />
        <StatCard
          label={t('agents.kpi_online')}
          value={active.data ? online : '—'}
          hint={t('agents.kpi_online_hint')}
          loading={active.isPending}
          icon={<IconUsers size={16} />}
        />
        <StatCard
          label={t('agents.kpi_orders_today')}
          value={active.data ? ordersToday : '—'}
          loading={active.isPending}
          icon={<IconUsers size={16} />}
        />
      </section>

      <section className="card overflow-hidden">
        <div className="border-b border-line px-4 py-3">
          <Segmented
            label={t('agents.title')}
            value={tab}
            onChange={setTab}
            options={[
              { value: 'list', label: t('agents.tab_list') },
              { value: 'stats', label: t('agents.tab_stats') },
              { value: 'map', label: t('agents.tab_map') },
            ]}
          />
        </div>
        {tab === 'list' && <ListTab readOnly={readOnly} onEdit={(agent) => setForm({ agent })} />}
        {tab === 'stats' && <StatsTab />}
        {tab === 'map' && <MapTab />}
      </section>

      <AgentFormModal open={form !== null} agent={form?.agent ?? null} onClose={() => setForm(null)} />
    </div>
  )
}

function ListTab({ readOnly, onEdit }: { readOnly: boolean; onEdit: (agent: Agent) => void }) {
  const { t } = useTranslation()
  const [page, setPage] = useState(1)
  const [text, setText] = useState('')
  const search = useDebounce(text.trim(), 300)
  const agents = useAgents({ page, page_size: PAGE_SIZE, search: search || undefined })
  const today = useActiveAgents()
  const toggle = useToggleAgent()
  const [resetting, setResetting] = useState<Agent | null>(null)
  const [blocking, setBlocking] = useState<Agent | null>(null)
  const [error, setError] = useState<string | null>(null)
  const rows = agents.data?.results ?? []
  const todayById = new Map((today.data ?? []).map((row) => [row.agent_id, row]))

  async function onToggle(agent: Agent) {
    setError(null)
    try {
      await toggle.mutateAsync(agent.id)
      setBlocking(null)
    } catch (err) {
      const apiError = toApiError(err)
      setError(errorMessage(apiError.code, apiError.message))
    }
  }

  return (
    <>
      <div className="flex justify-end border-b border-line px-4 py-3">
        <div className="w-full sm:w-72">
          <Input
            type="search"
            aria-label={t('common.search')}
            placeholder={t('agents.search_placeholder')}
            value={text}
            onChange={(event) => {
              setText(event.target.value)
              setPage(1)
            }}
          />
        </div>
      </div>
      {error && (
        <div className="px-4 pt-3">
          <Alert tone="error">{error}</Alert>
        </div>
      )}
      {agents.isError ? (
        <div className="p-4">
          <Alert tone="error">{t('common.load_error')}</Alert>
        </div>
      ) : !agents.isPending && rows.length === 0 ? (
        <EmptyState
          title={t('agents.empty')}
          text={search ? undefined : t('agents.empty_hint')}
          icon={<IconUsers />}
        />
      ) : (
        <>
          <div className="overflow-x-auto">
            <table className="w-full min-w-[820px] text-left text-sm">
              <thead className="table-head">
                <tr>
                  <th className="px-4 py-3">{t('agents.col_agent')}</th>
                  <th className="px-4 py-3">{t('agents.phone')}</th>
                  <th className="px-4 py-3 text-right">{t('agents.col_today')}</th>
                  <th className="px-4 py-3">{t('agents.col_last_seen')}</th>
                  <th className="px-4 py-3">{t('agents.col_status')}</th>
                  <th className="px-4 py-3 text-right">{t('common.actions')}</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-line">
                {agents.isPending
                  ? Array.from({ length: 4 }, (_, row) => (
                      <tr key={row}>
                        {Array.from({ length: 6 }, (__, cell) => (
                          <td key={cell} className="px-4 py-3">
                            <Skeleton className="h-6" />
                          </td>
                        ))}
                      </tr>
                    ))
                  : rows.map((agent) => {
                      const stats = todayById.get(agent.id)
                      return (
                        <tr key={agent.id} className={agent.is_active ? 'table-row' : 'table-row opacity-60'}>
                          <td className="px-4 py-3">
                            <p className="font-medium">{agent.full_name || agent.username}</p>
                            <p className="font-mono text-xs text-faint">{agent.username}</p>
                          </td>
                          <td className="px-4 py-3 whitespace-nowrap text-muted">
                            {formatPhone(agent.phone || null)}
                          </td>
                          <td className="px-4 py-3 text-right whitespace-nowrap tabular-nums">
                            {stats ? (
                              <>
                                {t('analytics.orders_n', { count: stats.orders_today })}
                                <span className="block text-xs text-faint">
                                  {formatMoney(stats.total_today)}
                                </span>
                              </>
                            ) : (
                              '—'
                            )}
                          </td>
                          <td className="px-4 py-3 text-xs whitespace-nowrap text-muted">
                            {agent.last_seen_at ? formatDateTime(agent.last_seen_at) : t('agents.never_seen')}
                          </td>
                          <td className="px-4 py-3">
                            {!agent.is_active ? (
                              <Badge tone="danger" dot>
                                {t('agents.status_blocked')}
                              </Badge>
                            ) : stats?.online ? (
                              <Badge tone="success" dot>
                                {t('agents.online')}
                              </Badge>
                            ) : (
                              <Badge dot>{t('agents.offline')}</Badge>
                            )}
                          </td>
                          <td className="px-4 py-3">
                            {!readOnly && (
                              <div className="flex justify-end gap-1">
                                <Button size="sm" variant="secondary" onClick={() => onEdit(agent)}>
                                  {t('products.edit')}
                                </Button>
                                <Button size="sm" variant="ghost" onClick={() => setResetting(agent)}>
                                  {t('agents.reset')}
                                </Button>
                                <Button
                                  size="sm"
                                  variant="ghost"
                                  className={agent.is_active ? 'text-red-600 dark:text-red-400' : undefined}
                                  onClick={() =>
                                    agent.is_active ? setBlocking(agent) : void onToggle(agent)
                                  }
                                >
                                  {agent.is_active ? t('agents.block') : t('agents.unblock')}
                                </Button>
                              </div>
                            )}
                          </td>
                        </tr>
                      )
                    })}
              </tbody>
            </table>
          </div>
          {agents.data && (
            <div className="border-t border-line px-3">
              <Pagination page={page} pageSize={PAGE_SIZE} count={agents.data.count} onPageChange={setPage} />
            </div>
          )}
        </>
      )}
      <AgentResetModal agent={resetting} onClose={() => setResetting(null)} />
      <ConfirmDialog
        open={blocking !== null}
        title={t('agents.block_title')}
        tone="danger"
        confirmLabel={t('agents.block')}
        pending={toggle.isPending}
        onClose={() => setBlocking(null)}
        onConfirm={() => blocking && void onToggle(blocking)}
      >
        {blocking && t('agents.block_text', { name: blocking.full_name || blocking.username })}
      </ConfirmDialog>
    </>
  )
}

function StatsTab() {
  const { t } = useTranslation()
  const [month, setMonth] = useState(currentMonth())
  const stats = useAgentStats(month)
  const rows = stats.data ?? []
  const hint = month === currentMonth() ? t('analytics.vs_same_days') : t('analytics.vs_prev_month')

  return (
    <div className="flex flex-col gap-4 p-4 sm:p-5">
      <div className="flex flex-wrap items-end justify-between gap-3">
        <p className="text-sm text-muted">
          {monthLabel(month, 'long')} · {hint}
        </p>
        <div className="w-44">
          <Input
            type="month"
            aria-label={t('analytics.month')}
            value={month}
            max={currentMonth()}
            onChange={(event) => event.target.value && setMonth(event.target.value)}
          />
        </div>
      </div>
      {stats.isError ? (
        <Alert tone="error">{t('common.load_error')}</Alert>
      ) : stats.isPending ? (
        <Skeleton className="h-64" />
      ) : rows.length === 0 ? (
        <EmptyState title={t('agents.empty')} icon={<IconUsers />} />
      ) : (
        <>
          <BarChart
            caption={t('agents.chart_title')}
            data={rows.map((row) => ({
              label: row.name.length > 12 ? `${row.name.slice(0, 11)}…` : row.name,
              title: row.name,
              values: { current: Number(row.revenue), previous: Number(row.prev_revenue) },
              display: { current: formatMoney(row.revenue), previous: formatMoney(row.prev_revenue) },
            }))}
            series={[
              { key: 'current', label: t('agents.series_current'), color: 'var(--chart-1)' },
              { key: 'previous', label: t('agents.series_previous'), color: 'var(--chart-2)' },
            ]}
            formatAxis={formatCompact}
            empty={t('analytics.no_sales')}
          />
          <div className="overflow-x-auto rounded-xl border border-line">
            <table className="w-full min-w-[720px] text-left text-sm" data-testid="agent-stats">
              <thead className="table-head">
                <tr>
                  <th className="px-4 py-2">{t('agents.col_agent')}</th>
                  <th className="px-4 py-2 text-right">{t('analytics.orders')}</th>
                  <th className="px-4 py-2 text-right">{t('analytics.revenue')}</th>
                  <th className="px-4 py-2 text-right">{t('agents.series_previous')}</th>
                  <th className="px-4 py-2 text-right">{t('agents.col_change')}</th>
                  <th className="px-4 py-2 text-right">{t('analytics.profit')}</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-line">
                {rows.map((row) => (
                  <tr key={row.agent_id}>
                    <td className="px-4 py-2 font-medium">
                      {row.name}
                      {!row.is_active && (
                        <span className="ml-2 text-xs text-faint">({t('agents.status_blocked')})</span>
                      )}
                    </td>
                    <td className="px-4 py-2 text-right tabular-nums">{row.orders_count}</td>
                    <td className="px-4 py-2 text-right font-medium whitespace-nowrap tabular-nums">
                      {formatMoney(row.revenue)}
                    </td>
                    <td className="px-4 py-2 text-right whitespace-nowrap text-muted tabular-nums">
                      {formatMoney(row.prev_revenue)}
                    </td>
                    <td className="px-4 py-2 text-right whitespace-nowrap tabular-nums">
                      {row.revenue_change_pct === null ? (
                        '—'
                      ) : (
                        <span
                          className={
                            row.revenue_change_pct >= 0
                              ? 'text-emerald-600 dark:text-emerald-400'
                              : 'text-red-600 dark:text-red-400'
                          }
                        >
                          {row.revenue_change_pct >= 0 ? '▲' : '▼'}{' '}
                          {Math.abs(row.revenue_change_pct).toFixed(1)}%
                        </span>
                      )}
                    </td>
                    <td className="px-4 py-2 text-right whitespace-nowrap text-muted tabular-nums">
                      {formatMoney(row.profit)}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </>
      )}
    </div>
  )
}

function MapTab() {
  const { t } = useTranslation()
  const live = useLiveLocations(true)
  const agents = useActiveAgents()
  const [agentId, setAgentId] = useState<string | null>(null)
  const [date, setDate] = useState(todayInTashkent())
  const route = useRoute(agentId, date)
  const points = agentId ? (route.data ?? []) : null
  const drawn = points?.filter((point) => point.accurate).length ?? 0

  return (
    <div className="flex flex-col">
      <div className="flex flex-wrap items-end gap-3 border-b border-line px-4 py-3">
        <div className="w-56">
          <Select
            label={t('agents.route_agent')}
            placeholder={t('agents.route_all')}
            options={(agents.data ?? []).map((row) => ({ value: row.agent_id, label: row.name }))}
            value={agentId ?? ''}
            onChange={(event) => setAgentId(event.target.value || null)}
          />
        </div>
        <div className="w-44">
          <Input
            type="date"
            label={t('agents.route_date')}
            value={date}
            max={todayInTashkent()}
            disabled={!agentId}
            onChange={(event) => event.target.value && setDate(event.target.value)}
          />
        </div>
        <p className="pb-2 text-xs text-muted" data-testid="map-status">
          {agentId
            ? route.isPending
              ? t('common.loading')
              : points && points.length > 0
                ? t('agents.route_points', { count: points.length, drawn })
                : t('agents.route_empty')
            : t('agents.live_hint', { count: live.data?.length ?? 0 })}
        </p>
      </div>
      {live.isError && (
        <div className="p-4">
          <Alert tone="error">{t('common.load_error')}</Alert>
        </div>
      )}
      <AgentsMap live={live.data ?? []} route={points} selectedId={agentId} onSelect={setAgentId} />
      <p className="px-4 py-3 text-xs text-faint">{t('agents.gps_note')}</p>
    </div>
  )
}

import { useMemo, useState } from 'react'
import { useTranslation } from 'react-i18next'

import { useAuthStore } from '@/features/auth/store'
import { toApiError } from '@/shared/api/errors'
import { useDebounce } from '@/shared/hooks/useDebounce'
import { errorMessage } from '@/shared/i18n'
import { Alert } from '@/shared/ui/Alert'
import { Button } from '@/shared/ui/Button'
import { ConfirmDialog } from '@/shared/ui/ConfirmDialog'
import { EmptyState } from '@/shared/ui/EmptyState'
import { IconAlert, IconGift, IconLayers, IconPlus, IconUpload } from '@/shared/ui/icons'
import { Input } from '@/shared/ui/Input'
import { PageHeader } from '@/shared/ui/PageHeader'
import { Pagination } from '@/shared/ui/Pagination'
import { Segmented } from '@/shared/ui/Segmented'
import { Skeleton } from '@/shared/ui/Skeleton'
import { StatCard } from '@/shared/ui/StatCard'
import { formatDate } from '@/shared/utils/date'
import { formatQuantity } from '@/shared/utils/quantity'

import { BulkRuleModal } from '../components/BulkRuleModal'
import { ReportPanel } from '../components/ReportPanel'
import { BudgetBar, RuleCondition, RuleStatusBadge } from '../components/RuleBits'
import { RuleFormModal } from '../components/RuleFormModal'
import { RuleImportModal } from '../components/RuleImportModal'
import { SimulatorPanel } from '../components/SimulatorPanel'
import { useArchiveBonusRule, useBonusReport, useBonusRules, useToggleBonusRule } from '../hooks'
import type { BonusRule } from '../types'
import { toMilli, fromMilli } from '../utils'

const PAGE_SIZE = 25
type Tab = 'rules' | 'simulator' | 'report'

export default function BonusesPage() {
  const { t } = useTranslation()
  const readOnly = useAuthStore((state) => Boolean(state.user?.subscription_read_only))
  const [tab, setTab] = useState<Tab>('rules')
  const [editing, setEditing] = useState<{ rule: BonusRule | null } | null>(null)
  const [bulkOpen, setBulkOpen] = useState(false)
  const [importOpen, setImportOpen] = useState(false)
  const allTime = useBonusReport({})
  const kpis = useMemo(() => {
    const rows = (allTime.data ?? []).filter((row) => !row.is_archived)
    return {
      active: rows.filter((row) => row.status === 'active').length,
      exhausted: rows.filter((row) => row.status === 'exhausted').length,
      given: fromMilli((allTime.data ?? []).reduce((sum, row) => sum + toMilli(row.bonus_given), 0)),
    }
  }, [allTime.data])

  return (
    <div className="flex flex-col gap-6">
      <PageHeader
        title={t('bonuses.title')}
        subtitle={t('bonuses.subtitle')}
        actions={
          !readOnly && (
            <>
              <Button variant="secondary" onClick={() => setImportOpen(true)}>
                <IconUpload size={16} />
                {t('bonuses.import_button')}
              </Button>
              <Button variant="secondary" onClick={() => setBulkOpen(true)}>
                <IconLayers size={16} />
                {t('bonuses.bulk_button')}
              </Button>
              <Button onClick={() => setEditing({ rule: null })}>
                <IconPlus size={16} />
                {t('bonuses.new_rule')}
              </Button>
            </>
          )
        }
      />

      <section className="grid grid-cols-2 gap-3 sm:grid-cols-3 sm:gap-4">
        <StatCard
          label={t('bonuses.kpi_active')}
          value={allTime.data ? kpis.active : '—'}
          loading={allTime.isPending}
          icon={<IconGift size={16} />}
        />
        <StatCard
          label={t('bonuses.kpi_exhausted')}
          value={allTime.data ? kpis.exhausted : '—'}
          tone={kpis.exhausted > 0 ? 'warning' : 'default'}
          loading={allTime.isPending}
          icon={<IconAlert size={16} />}
          onClick={kpis.exhausted > 0 ? () => setTab('rules') : undefined}
        />
        <StatCard
          label={t('bonuses.kpi_given')}
          value={allTime.data ? formatQuantity(kpis.given) : '—'}
          hint={t('bonuses.kpi_given_hint')}
          loading={allTime.isPending}
          icon={<IconGift size={16} />}
        />
      </section>

      <section className="card overflow-hidden">
        <div className="border-b border-line px-4 py-3">
          <Segmented
            label={t('bonuses.title')}
            value={tab}
            onChange={setTab}
            options={[
              { value: 'rules', label: t('bonuses.tab_rules') },
              { value: 'simulator', label: t('bonuses.tab_simulator') },
              { value: 'report', label: t('bonuses.tab_report') },
            ]}
          />
        </div>
        {tab === 'rules' && <RulesTab readOnly={readOnly} onEdit={(rule) => setEditing({ rule })} />}
        {tab === 'simulator' && <SimulatorPanel />}
        {tab === 'report' && <ReportPanel />}
      </section>

      <RuleFormModal open={editing !== null} rule={editing?.rule ?? null} onClose={() => setEditing(null)} />
      <BulkRuleModal open={bulkOpen} onClose={() => setBulkOpen(false)} />
      <RuleImportModal open={importOpen} onClose={() => setImportOpen(false)} />
    </div>
  )
}

function RulesTab({ readOnly, onEdit }: { readOnly: boolean; onEdit: (rule: BonusRule) => void }) {
  const { t } = useTranslation()
  const [archived, setArchived] = useState(false)
  const [page, setPage] = useState(1)
  const [searchText, setSearchText] = useState('')
  const search = useDebounce(searchText.trim(), 300)
  const rules = useBonusRules({ page, page_size: PAGE_SIZE, archived, search: search || undefined })
  const toggle = useToggleBonusRule()
  const archive = useArchiveBonusRule()
  const [archiving, setArchiving] = useState<BonusRule | null>(null)
  const [actionError, setActionError] = useState<string | null>(null)
  const rows = rules.data?.results ?? []

  async function onToggle(rule: BonusRule) {
    setActionError(null)
    try {
      await toggle.mutateAsync({ id: rule.id, is_active: !rule.is_active })
    } catch (error) {
      const apiError = toApiError(error)
      setActionError(apiError.fields.is_active?.join(' ') ?? errorMessage(apiError.code, apiError.message))
    }
  }

  return (
    <>
      <div className="flex flex-wrap items-end justify-between gap-3 border-b border-line px-4 py-3">
        <Segmented
          label={t('bonuses.tab_rules')}
          value={archived ? 'archived' : 'current'}
          onChange={(value) => {
            setArchived(value === 'archived')
            setPage(1)
          }}
          options={[
            { value: 'current', label: t('bonuses.filter_current') },
            { value: 'archived', label: t('bonuses.filter_archived') },
          ]}
        />
        <div className="w-full sm:w-72">
          <Input
            type="search"
            aria-label={t('common.search')}
            placeholder={t('bonuses.search_placeholder')}
            value={searchText}
            onChange={(event) => {
              setSearchText(event.target.value)
              setPage(1)
            }}
          />
        </div>
      </div>
      {actionError && (
        <div className="px-4 pt-3">
          <Alert tone="error">{actionError}</Alert>
        </div>
      )}

      {rules.isError ? (
        <div className="p-4">
          <Alert tone="error">{t('common.load_error')}</Alert>
        </div>
      ) : !rules.isPending && rows.length === 0 ? (
        <EmptyState
          title={archived ? t('bonuses.empty_archived') : t('bonuses.empty')}
          text={archived || search ? undefined : t('bonuses.empty_hint')}
          icon={<IconGift />}
        />
      ) : (
        <>
          <div className="overflow-x-auto">
            <table className="w-full min-w-[860px] text-left text-sm">
              <thead className="table-head">
                <tr>
                  <th scope="col" className="px-4 py-3">
                    {t('bonuses.col_rule')}
                  </th>
                  <th scope="col" className="px-4 py-3">
                    {t('bonuses.col_condition')}
                  </th>
                  <th scope="col" className="px-4 py-3">
                    {t('bonuses.col_budget')}
                  </th>
                  <th scope="col" className="px-4 py-3">
                    {t('bonuses.col_period')}
                  </th>
                  <th scope="col" className="px-4 py-3">
                    {t('bonuses.col_status')}
                  </th>
                  <th scope="col" className="px-4 py-3 text-right">
                    {t('common.actions')}
                  </th>
                </tr>
              </thead>
              <tbody className="divide-y divide-line">
                {rules.isPending
                  ? Array.from({ length: 4 }, (_, row) => (
                      <tr key={row}>
                        {Array.from({ length: 6 }, (__, cell) => (
                          <td key={cell} className="px-4 py-3">
                            <Skeleton className="h-6" />
                          </td>
                        ))}
                      </tr>
                    ))
                  : rows.map((rule) => (
                      <tr key={rule.id} className="table-row">
                        <td className="px-4 py-3">
                          {rule.product ? (
                            <>
                              <p className="font-medium">{rule.product.name}</p>
                              <p className="text-xs text-faint">{rule.product.code}</p>
                            </>
                          ) : rule.category ? (
                            <>
                              <p className="font-medium">{rule.category.name}</p>
                              <p className="text-xs text-faint">{t('bonuses.scope_category')}</p>
                            </>
                          ) : (
                            <p className="font-medium">{t('bonuses.scope_all')}</p>
                          )}
                        </td>
                        <td className="px-4 py-3">
                          <RuleCondition
                            buy={rule.buy_qty}
                            bonus={rule.bonus_qty}
                            unit={rule.product?.unit}
                          />
                          <p className="text-xs text-faint">
                            {rule.is_repeatable ? t('bonuses.repeat_each') : t('bonuses.repeat_once')}
                          </p>
                        </td>
                        <td className="px-4 py-3">
                          <BudgetBar rule={rule} />
                        </td>
                        <td className="px-4 py-3 text-xs whitespace-nowrap text-muted">
                          {rule.starts_at || rule.ends_at
                            ? `${formatDate(rule.starts_at)} – ${formatDate(rule.ends_at)}`
                            : t('bonuses.no_period')}
                        </td>
                        <td className="px-4 py-3">
                          <RuleStatusBadge status={rule.status} />
                        </td>
                        <td className="px-4 py-3">
                          {!readOnly && !rule.is_archived && (
                            <div className="flex justify-end gap-2">
                              <Button
                                size="sm"
                                variant="secondary"
                                onClick={() => void onToggle(rule)}
                                disabled={toggle.isPending}
                              >
                                {rule.is_active ? t('bonuses.pause') : t('bonuses.activate')}
                              </Button>
                              <Button size="sm" variant="secondary" onClick={() => onEdit(rule)}>
                                {t('bonuses.edit')}
                              </Button>
                              <Button size="sm" variant="ghost" onClick={() => setArchiving(rule)}>
                                {t('bonuses.archive')}
                              </Button>
                            </div>
                          )}
                        </td>
                      </tr>
                    ))}
              </tbody>
            </table>
          </div>
          {rules.data && (
            <div className="border-t border-line px-3">
              <Pagination page={page} pageSize={PAGE_SIZE} count={rules.data.count} onPageChange={setPage} />
            </div>
          )}
        </>
      )}

      <ConfirmDialog
        open={archiving !== null}
        title={t('bonuses.archive_title')}
        tone="danger"
        confirmLabel={t('bonuses.archive')}
        pending={archive.isPending}
        onClose={() => setArchiving(null)}
        onConfirm={() => {
          if (!archiving) return
          archive.mutate(archiving.id, { onSettled: () => setArchiving(null) })
        }}
      >
        {t('bonuses.archive_text')}
      </ConfirmDialog>
    </>
  )
}

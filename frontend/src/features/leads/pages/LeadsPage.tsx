import { keepPreviousData, useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useState, type ReactNode } from 'react'
import { useTranslation } from 'react-i18next'

import { toApiError } from '@/shared/api/errors'
import { useDebounce } from '@/shared/hooks/useDebounce'
import { errorMessage } from '@/shared/i18n'
import { Alert } from '@/shared/ui/Alert'
import { Badge } from '@/shared/ui/Badge'
import { Button } from '@/shared/ui/Button'
import { cn } from '@/shared/ui/cn'
import { EmptyState } from '@/shared/ui/EmptyState'
import { IconSearch, IconUsers } from '@/shared/ui/icons'
import { fieldClass, Input } from '@/shared/ui/Input'
import { Modal } from '@/shared/ui/Modal'
import { PageHeader } from '@/shared/ui/PageHeader'
import { Pagination } from '@/shared/ui/Pagination'
import { Segmented } from '@/shared/ui/Segmented'
import { Select } from '@/shared/ui/Select'
import { Skeleton } from '@/shared/ui/Skeleton'
import { formatDateTime } from '@/shared/utils/date'

import { getLeadSummary, leadKeys, listLeads, updateLead } from '../api'
import { contactOf, STATUS_TONE } from '../leadSchema'
import { LEAD_STATUSES, type Lead, type LeadFilter, type LeadStatus } from '../types'

const PAGE_SIZE = 25
const TABS: readonly LeadFilter[] = [...LEAD_STATUSES, 'all']

/** Owner: trial requests from the landing page. Call, then move the lead along. */
export default function LeadsPage() {
  const { t } = useTranslation()
  const [tab, setTab] = useState<LeadFilter>('new')
  const [page, setPage] = useState(1)
  const [search, setSearch] = useState('')
  const term = useDebounce(search.trim(), 300)
  const [selected, setSelected] = useState<Lead | null>(null)

  const summary = useQuery({ queryKey: leadKeys.summary(), queryFn: getLeadSummary, refetchInterval: 60_000 })
  const query = useQuery({
    queryKey: leadKeys.list(tab, term, page),
    queryFn: () => listLeads(tab, term, page),
    placeholderData: keepPreviousData,
    refetchInterval: 60_000,
  })

  return (
    <div className="flex flex-col gap-6">
      <PageHeader title={t('leads.title')} subtitle={t('leads.subtitle')} />
      <section className="card overflow-hidden">
        <div className="flex flex-col gap-3 border-b border-line px-5 py-3 lg:flex-row lg:items-center lg:justify-between">
          <div className="overflow-x-auto">
            <Segmented
              label={t('leads.title')}
              value={tab}
              onChange={(value) => {
                setTab(value)
                setPage(1)
              }}
              options={TABS.map((value) => ({
                value,
                label: (
                  <span className="whitespace-nowrap">
                    {t(`leads.tab_${value}`)}
                    {summary.data ? <span className="ml-1 text-faint">{summary.data[value]}</span> : null}
                  </span>
                ),
              }))}
            />
          </div>
          <div className="relative lg:w-72">
            <span className="pointer-events-none absolute top-1/2 left-3 -translate-y-1/2 text-faint">
              <IconSearch size={16} />
            </span>
            <Input
              aria-label={t('leads.search')}
              placeholder={t('leads.search')}
              className="w-full pl-9"
              value={search}
              onChange={(event) => {
                setSearch(event.target.value)
                setPage(1)
              }}
            />
          </div>
        </div>
        {query.isError ? (
          <div className="p-5">
            <Alert tone="error">{t('common.load_error')}</Alert>
          </div>
        ) : !query.data ? (
          <div className="p-5">
            <Skeleton className="h-40" />
          </div>
        ) : query.data.results.length === 0 ? (
          <EmptyState icon={<IconUsers />} title={t('leads.empty')} text={t('leads.empty_text')} />
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full min-w-[820px] text-left text-sm" data-testid="leads-table">
              <thead className="table-head">
                <tr>
                  <th className="px-4 py-3">{t('leads.col_date')}</th>
                  <th className="px-4 py-3">{t('leads.col_lead')}</th>
                  <th className="px-4 py-3">{t('leads.col_phone')}</th>
                  <th className="px-4 py-3">{t('leads.col_business')}</th>
                  <th className="px-4 py-3">{t('leads.col_source')}</th>
                  <th className="px-4 py-3">{t('leads.col_status')}</th>
                  <th className="px-4 py-3" />
                </tr>
              </thead>
              <tbody className="divide-y divide-line">
                {query.data.results.map((lead) => (
                  <tr key={lead.id}>
                    <td className="px-4 py-2 whitespace-nowrap text-muted">
                      {formatDateTime(lead.created_at)}
                    </td>
                    <td className="px-4 py-2">
                      <p className="font-medium">{lead.name}</p>
                      {lead.business_name && <p className="text-xs text-faint">{lead.business_name}</p>}
                    </td>
                    <td className="px-4 py-2 whitespace-nowrap">
                      <ContactLink lead={lead} className="text-brand-500 hover:underline" />
                    </td>
                    <td className="px-4 py-2">{t(`leads.business_${lead.business_type}`)}</td>
                    <td className="px-4 py-2">{t(`leads.source_${lead.source}`)}</td>
                    <td className="px-4 py-2">
                      <Badge tone={STATUS_TONE[lead.status]} dot>
                        {t(`leads.status_${lead.status}`)}
                      </Badge>
                    </td>
                    <td className="px-4 py-2 text-right">
                      <Button size="sm" variant="secondary" onClick={() => setSelected(lead)}>
                        {t('leads.open')}
                      </Button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
        {query.data && query.data.count > PAGE_SIZE && (
          <div className="px-4">
            <Pagination page={page} pageSize={PAGE_SIZE} count={query.data.count} onPageChange={setPage} />
          </div>
        )}
      </section>
      {selected && <LeadModal key={selected.id} lead={selected} onClose={() => setSelected(null)} />}
    </div>
  )
}

function LeadModal({ lead, onClose }: { lead: Lead; onClose: () => void }) {
  const { t } = useTranslation()
  const queryClient = useQueryClient()
  const [status, setStatus] = useState<LeadStatus>(lead.status)
  const [note, setNote] = useState(lead.note)
  const [error, setError] = useState<string | null>(null)
  const save = useMutation({
    mutationFn: () => updateLead(lead.id, { status, note: note.trim() }),
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: leadKeys.all })
      onClose()
    },
    onError: (err) => {
      const apiError = toApiError(err)
      setError(Object.values(apiError.fields).flat()[0] ?? errorMessage(apiError.code, apiError.message))
    },
  })
  const unchanged = status === lead.status && note.trim() === lead.note

  return (
    <Modal
      open
      title={lead.name}
      onClose={onClose}
      footer={
        <div className="flex w-full flex-wrap justify-end gap-2">
          <Button variant="ghost" onClick={onClose}>
            {t('common.cancel')}
          </Button>
          <Button disabled={unchanged} loading={save.isPending} onClick={() => save.mutate()}>
            {t('leads.save')}
          </Button>
        </div>
      }
    >
      <div className="flex flex-col gap-4 text-sm" data-testid="lead-modal">
        {error && <Alert tone="error">{error}</Alert>}
        <ContactLink
          lead={lead}
          prefix
          className="inline-flex h-11 items-center justify-center gap-2 rounded-xl bg-emerald-600 px-4 font-semibold text-white hover:bg-emerald-700"
        />
        <dl className="grid grid-cols-2 gap-3 rounded-xl bg-subtle p-3">
          <Detail label={t('leads.col_business')}>
            {t(`leads.business_${lead.business_type}`)}
            {lead.business_name && <span className="block text-muted">{lead.business_name}</span>}
          </Detail>
          <Detail label={t('leads.col_source')}>{t(`leads.source_${lead.source}`)}</Detail>
          <Detail label={t('leads.col_date')}>{formatDateTime(lead.created_at)}</Detail>
          <Detail label={t('leads.language')}>{lead.language.toUpperCase()}</Detail>
          {lead.contacted_at && (
            <Detail label={t('leads.contacted_at')}>{formatDateTime(lead.contacted_at)}</Detail>
          )}
          {lead.handled_by_name && <Detail label={t('leads.handled_by')}>{lead.handled_by_name}</Detail>}
        </dl>
        <div>
          <p className="text-xs font-medium text-muted">{t('leads.message')}</p>
          <p className={cn('mt-1 whitespace-pre-line', !lead.message && 'text-faint')}>
            {lead.message || t('leads.no_message')}
          </p>
        </div>
        <Select
          label={t('leads.status')}
          value={status}
          onChange={(event) => setStatus(event.target.value as LeadStatus)}
          options={LEAD_STATUSES.map((value) => ({ value, label: t(`leads.status_${value}`) }))}
        />
        <div className="flex flex-col gap-1.5">
          <label htmlFor="lead-note" className="text-xs font-medium text-muted">
            {t('leads.note')}
          </label>
          <textarea
            id="lead-note"
            rows={3}
            maxLength={500}
            value={note}
            placeholder={t('leads.note_placeholder')}
            onChange={(event) => setNote(event.target.value)}
            className={cn(fieldClass, 'h-auto border-line py-2')}
          />
        </div>
      </div>
    </Modal>
  )
}

function ContactLink({ lead, className, prefix }: { lead: Lead; className: string; prefix?: boolean }) {
  const { t } = useTranslation()
  const contact = contactOf(lead)
  const action = contact.kind === 'phone' ? t('leads.call') : t('leads.open_instagram')
  return contact.kind === 'phone' ? (
    <a className={className} href={contact.href}>
      {prefix ? `${action} · ${contact.label}` : contact.label}
    </a>
  ) : (
    <a className={className} href={contact.href} target="_blank" rel="noreferrer">
      {prefix ? `${action} · ${contact.label}` : contact.label}
    </a>
  )
}

function Detail({ label, children }: { label: string; children: ReactNode }) {
  return (
    <div>
      <dt className="text-xs text-muted">{label}</dt>
      <dd>{children}</dd>
    </div>
  )
}

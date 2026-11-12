import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useEffect, useState } from 'react'
import { useTranslation } from 'react-i18next'

import { toApiError } from '@/shared/api/errors'
import { errorMessage } from '@/shared/i18n'
import { Alert } from '@/shared/ui/Alert'
import { Badge } from '@/shared/ui/Badge'
import { Button } from '@/shared/ui/Button'
import { EmptyState } from '@/shared/ui/EmptyState'
import { IconWallet } from '@/shared/ui/icons'
import { Input } from '@/shared/ui/Input'
import { Modal } from '@/shared/ui/Modal'
import { PageHeader } from '@/shared/ui/PageHeader'
import { Pagination } from '@/shared/ui/Pagination'
import { Segmented } from '@/shared/ui/Segmented'
import { Skeleton } from '@/shared/ui/Skeleton'
import { formatDate, formatDateTime } from '@/shared/utils/date'
import { formatMoney } from '@/shared/utils/money'

import {
  approvePaymentRequest,
  billingKeys,
  getReceiptBlob,
  listPaymentRequests,
  rejectPaymentRequest,
  type AdminPaymentRequest,
  type RequestStatus,
} from '../api'

const TONE: Record<RequestStatus, 'info' | 'warning' | 'success' | 'danger' | 'neutral'> = {
  pending: 'neutral',
  submitted: 'warning',
  approved: 'success',
  rejected: 'danger',
  cancelled: 'neutral',
}

/** Owner: receipts to check. Approving extends the shop by the invoiced period. */
export default function PaymentRequestsPage() {
  const { t } = useTranslation()
  const [tab, setTab] = useState<'submitted' | 'all'>('submitted')
  const [page, setPage] = useState(1)
  const [selected, setSelected] = useState<AdminPaymentRequest | null>(null)
  const query = useQuery({
    queryKey: billingKeys.queue(tab, page),
    queryFn: () => listPaymentRequests(tab, page),
    refetchInterval: 60_000,
  })

  return (
    <div className="flex flex-col gap-6">
      <PageHeader title={t('billing.admin_title')} subtitle={t('billing.admin_subtitle')} />
      <section className="card overflow-hidden">
        <div className="border-b border-line px-5 py-3">
          <Segmented
            label={t('billing.admin_title')}
            value={tab}
            onChange={(value) => {
              setTab(value)
              setPage(1)
            }}
            options={[
              { value: 'submitted', label: t('billing.tab_review') },
              { value: 'all', label: t('billing.tab_all') },
            ]}
          />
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
          <EmptyState icon={<IconWallet />} title={t('billing.queue_empty')} />
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full min-w-[720px] text-left text-sm" data-testid="payment-requests">
              <thead className="table-head">
                <tr>
                  <th className="px-4 py-3">{t('billing.shop')}</th>
                  <th className="px-4 py-3">{t('billing.reference')}</th>
                  <th className="px-4 py-3">{t('shops.sub_period')}</th>
                  <th className="px-4 py-3 text-right">{t('shops.sub_amount')}</th>
                  <th className="px-4 py-3">{t('billing.sent')}</th>
                  <th className="px-4 py-3">{t('billing.status')}</th>
                  <th className="px-4 py-3" />
                </tr>
              </thead>
              <tbody className="divide-y divide-line">
                {query.data.results.map((item) => (
                  <tr key={item.id}>
                    <td className="px-4 py-2">
                      <p className="font-medium">{item.shop.name}</p>
                      <p className="text-xs text-faint">
                        {item.shop.plan_expires_at
                          ? t('billing.until', { date: formatDate(item.shop.plan_expires_at) })
                          : t('shops.sub_unlimited')}
                      </p>
                    </td>
                    <td className="px-4 py-2 font-mono">{item.reference}</td>
                    <td className="px-4 py-2">{t(`shops.period_${item.period}`)}</td>
                    <td className="px-4 py-2 text-right font-semibold tabular-nums">
                      {formatMoney(item.amount)}
                    </td>
                    <td className="px-4 py-2 whitespace-nowrap text-muted">
                      {item.submitted_at ? formatDateTime(item.submitted_at) : '—'}
                    </td>
                    <td className="px-4 py-2">
                      <Badge tone={TONE[item.status]} dot>
                        {t(`billing.status_${item.status}`)}
                      </Badge>
                    </td>
                    <td className="px-4 py-2 text-right">
                      {item.has_receipt && (
                        <Button size="sm" variant="secondary" onClick={() => setSelected(item)}>
                          {item.status === 'submitted' ? t('billing.review') : t('billing.view')}
                        </Button>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
        {query.data && query.data.count > 25 && (
          <div className="px-4">
            <Pagination page={page} pageSize={25} count={query.data.count} onPageChange={setPage} />
          </div>
        )}
      </section>
      {selected && <ReviewModal item={selected} onClose={() => setSelected(null)} />}
    </div>
  )
}

function ReviewModal({ item, onClose }: { item: AdminPaymentRequest; onClose: () => void }) {
  const { t } = useTranslation()
  const queryClient = useQueryClient()
  const [url, setUrl] = useState<string | null>(null)
  const [reason, setReason] = useState('')
  const [rejecting, setRejecting] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const isPdf = item.receipt_type === 'application/pdf'

  useEffect(() => {
    let objectUrl: string | null = null
    void getReceiptBlob(item.id).then((blob) => {
      objectUrl = URL.createObjectURL(blob)
      setUrl(objectUrl)
    })
    return () => {
      if (objectUrl) URL.revokeObjectURL(objectUrl)
    }
  }, [item.id])

  const done = async () => {
    await queryClient.invalidateQueries({ queryKey: billingKeys.all })
    onClose()
  }
  const onError = (err: unknown) => {
    const apiError = toApiError(err)
    setError(Object.values(apiError.fields).flat()[0] ?? errorMessage(apiError.code, apiError.message))
  }
  const approve = useMutation({ mutationFn: () => approvePaymentRequest(item.id), onSuccess: done, onError })
  const reject = useMutation({
    mutationFn: () => rejectPaymentRequest(item.id, reason.trim()),
    onSuccess: done,
    onError,
  })
  const review = item.status === 'submitted'

  return (
    <Modal
      open
      size="lg"
      title={`${item.shop.name} · ${item.reference}`}
      onClose={onClose}
      footer={
        review && (
          <div className="flex w-full flex-wrap justify-end gap-2">
            {rejecting ? (
              <Button
                variant="danger"
                disabled={reason.trim().length < 3}
                loading={reject.isPending}
                onClick={() => reject.mutate()}
              >
                {t('billing.reject_confirm')}
              </Button>
            ) : (
              <Button
                variant="ghost"
                className="text-red-600 dark:text-red-400"
                onClick={() => setRejecting(true)}
              >
                {t('billing.reject')}
              </Button>
            )}
            <Button loading={approve.isPending} onClick={() => approve.mutate()}>
              {t('billing.approve', { amount: formatMoney(item.amount, { currency: true }) })}
            </Button>
          </div>
        )
      }
    >
      <div className="flex flex-col gap-3 text-sm" data-testid="review-modal">
        {error && <Alert tone="error">{error}</Alert>}
        <dl className="grid grid-cols-2 gap-2 rounded-xl bg-subtle p-3 sm:grid-cols-4">
          <div>
            <dt className="text-xs text-muted">{t('shops.sub_amount')}</dt>
            <dd className="font-semibold tabular-nums">{formatMoney(item.amount)}</dd>
          </div>
          <div>
            <dt className="text-xs text-muted">{t('shops.sub_period')}</dt>
            <dd>{t(`shops.period_${item.period}`)}</dd>
          </div>
          <div>
            <dt className="text-xs text-muted">{t('billing.reference')}</dt>
            <dd className="font-mono">{item.reference}</dd>
          </div>
          <div>
            <dt className="text-xs text-muted">{t('billing.sent')}</dt>
            <dd>{item.submitted_at ? formatDateTime(item.submitted_at) : '—'}</dd>
          </div>
        </dl>
        {item.payer_note && <p className="text-muted">“{item.payer_note}”</p>}
        {item.reject_reason && <Alert tone="warning">{item.reject_reason}</Alert>}
        {review && <p className="text-xs text-muted">{t('billing.check_hint')}</p>}
        {!url ? (
          <Skeleton className="h-80" />
        ) : isPdf ? (
          <a className="text-brand-500 hover:underline" href={url} target="_blank" rel="noreferrer">
            {t('billing.open_pdf')}
          </a>
        ) : (
          <img
            src={url}
            alt={t('billing.receipt')}
            className="max-h-[60vh] w-full rounded-xl object-contain"
          />
        )}
        {rejecting && (
          <Input
            label={t('billing.reject_reason')}
            placeholder={t('billing.reject_placeholder')}
            maxLength={300}
            value={reason}
            autoFocus
            onChange={(event) => setReason(event.target.value)}
          />
        )}
      </div>
    </Modal>
  )
}

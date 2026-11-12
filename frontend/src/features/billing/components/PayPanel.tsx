import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useEffect, useRef, useState } from 'react'
import { useTranslation } from 'react-i18next'

import { pricingKeys } from '@/features/admin/hooks'
import type { PriceQuote } from '@/features/admin/types'
import { fetchMe } from '@/features/auth/api'
import { useAuthStore } from '@/features/auth/store'
import { toApiError } from '@/shared/api/errors'
import { errorMessage } from '@/shared/i18n'
import { Alert } from '@/shared/ui/Alert'
import { Button } from '@/shared/ui/Button'
import { cn } from '@/shared/ui/cn'
import { CopyButton } from '@/shared/ui/CopyButton'
import { Input } from '@/shared/ui/Input'
import { formatDateTime } from '@/shared/utils/date'
import { formatMoney } from '@/shared/utils/money'

import {
  billingKeys,
  cancelPaymentRequest,
  createPaymentRequest,
  getBilling,
  uploadReceipt,
  type PayPeriod,
  type PaymentRequest,
} from '../api'

function firstError(error: unknown): string {
  const apiError = toApiError(error)
  return Object.values(apiError.fields).flat()[0] ?? errorMessage(apiError.code, apiError.message)
}

/**
 * Shop admin: pay the subscription without calling anyone. Pick a period → invoice with a unique
 * reference and the platform's card/bank details → pay in any bank app → upload the receipt →
 * the platform confirms and the subscription extends automatically.
 */
export function PayPanel({ quotes }: { quotes: PriceQuote[] }) {
  const { t } = useTranslation()
  const queryClient = useQueryClient()
  const [error, setError] = useState<string | null>(null)
  const state = useQuery({
    queryKey: billingKeys.state,
    queryFn: getBilling,
    // While a receipt is under review, look for the decision every 30 s.
    refetchInterval: (query) => (query.state.data?.open?.status === 'submitted' ? 30_000 : false),
  })
  const openStatus = state.data?.open?.status
  const previous = useRef(openStatus)

  // Approved while the page is open: refresh the subscription block and lift read-only mode.
  useEffect(() => {
    if (previous.current === 'submitted' && !openStatus && state.data?.history[0]?.status === 'approved') {
      void queryClient.invalidateQueries({ queryKey: pricingKeys.mine })
      void fetchMe().then((user) => useAuthStore.getState().setUser(user))
    }
    previous.current = openStatus
  }, [openStatus, queryClient, state.data])

  const onDone = (data: PaymentRequest) => {
    setError(null)
    queryClient.setQueryData(billingKeys.state, (old: typeof state.data) =>
      old ? { ...old, open: ['pending', 'submitted'].includes(data.status) ? data : null } : old,
    )
    void queryClient.invalidateQueries({ queryKey: billingKeys.state })
  }
  const create = useMutation({
    mutationFn: createPaymentRequest,
    onSuccess: onDone,
    onError: (e) => setError(firstError(e)),
  })
  const cancel = useMutation({
    mutationFn: cancelPaymentRequest,
    onSuccess: onDone,
    onError: (e) => setError(firstError(e)),
  })

  if (!state.data) return null
  if (!state.data.enabled) return <p className="text-xs text-muted">{t('subscription.how_to_pay')}</p>

  const open = state.data.open
  const lastRejected = !open && state.data.history[0]?.status === 'rejected' ? state.data.history[0] : null

  return (
    <section className="flex flex-col gap-3 rounded-xl border border-line p-4" data-testid="pay-panel">
      <div>
        <h3 className="text-sm font-semibold">{t('billing.title')}</h3>
        <p className="text-xs text-muted">{t('billing.subtitle')}</p>
      </div>
      {error && <Alert tone="error">{error}</Alert>}
      {lastRejected && (
        <Alert tone="warning">
          {t('billing.rejected', { ref: lastRejected.reference, reason: lastRejected.reject_reason })}
        </Alert>
      )}
      {!open ? (
        <PeriodChooser
          quotes={quotes}
          pending={create.isPending}
          onChoose={(period) => create.mutate(period)}
        />
      ) : (
        <Invoice
          request={open}
          details={state.data.details}
          onUploaded={onDone}
          onCancel={() => cancel.mutate(open.id)}
          cancelling={cancel.isPending}
        />
      )}
    </section>
  )
}

function PeriodChooser({
  quotes,
  pending,
  onChoose,
}: {
  quotes: PriceQuote[]
  pending: boolean
  onChoose: (period: PayPeriod) => void
}) {
  const { t } = useTranslation()
  const [period, setPeriod] = useState<PayPeriod>('3m')
  const chosen = quotes.find((quote) => quote.period === period)
  return (
    <div className="flex flex-col gap-3">
      <div
        className="grid grid-cols-2 gap-2 sm:grid-cols-4"
        role="radiogroup"
        aria-label={t('shops.sub_period')}
      >
        {quotes.map((quote) => (
          <button
            key={quote.period}
            type="button"
            role="radio"
            aria-checked={period === quote.period}
            onClick={() => setPeriod(quote.period as PayPeriod)}
            className={cn(
              'rounded-xl border p-3 text-left transition-colors',
              period === quote.period
                ? 'border-brand-500 bg-brand-500/10'
                : 'border-line hover:border-line-strong hover:bg-subtle',
            )}
          >
            <span className="block text-xs text-muted">{t(`shops.period_${quote.period}`)}</span>
            <span className="block font-semibold tabular-nums">{formatMoney(quote.price)}</span>
            {Number(quote.discount_percent) > 0 && (
              <span className="block text-xs text-emerald-600 dark:text-emerald-400">
                −{String(Number(quote.discount_percent)).replace('.', ',')}%
              </span>
            )}
          </button>
        ))}
      </div>
      <Button className="self-start" loading={pending} onClick={() => onChoose(period)}>
        {t('billing.pay', { amount: chosen ? formatMoney(chosen.price, { currency: true }) : '' })}
      </Button>
    </div>
  )
}

function Invoice({
  request,
  details,
  onUploaded,
  onCancel,
  cancelling,
}: {
  request: PaymentRequest
  details: { pay_card_number: string; pay_card_holder: string; pay_details: string } | null
  onUploaded: (data: PaymentRequest) => void
  onCancel: () => void
  cancelling: boolean
}) {
  const { t } = useTranslation()
  const [file, setFile] = useState<File | null>(null)
  const [note, setNote] = useState('')
  const [error, setError] = useState<string | null>(null)
  const upload = useMutation({
    mutationFn: () => uploadReceipt(request.id, file as File, note.trim()),
    onSuccess: (data) => {
      setFile(null)
      setNote('')
      onUploaded(data)
    },
    onError: (e) => setError(firstError(e)),
  })
  const submitted = request.status === 'submitted'
  const amount = request.amount.replace(/\.00$/, '')

  return (
    <div className="flex flex-col gap-3 text-sm" data-testid="invoice">
      {submitted && (
        <Alert tone="info">
          {t('billing.under_review', {
            time: request.submitted_at ? formatDateTime(request.submitted_at) : '',
          })}
        </Alert>
      )}
      <dl className="grid gap-3 rounded-xl bg-subtle p-3 sm:grid-cols-2">
        <div>
          <dt className="text-xs text-muted">
            {t('billing.amount', { period: t(`shops.period_${request.period}`) })}
          </dt>
          <dd className="flex items-center gap-2">
            <span className="text-xl font-bold tabular-nums">
              {formatMoney(request.amount, { currency: true })}
            </span>
            <CopyButton text={amount} />
          </dd>
        </div>
        <div>
          <dt className="text-xs text-muted">{t('billing.reference')}</dt>
          <dd className="flex items-center gap-2">
            <span className="font-mono text-lg font-semibold tracking-wider">{request.reference}</span>
            <CopyButton text={request.reference} />
          </dd>
        </div>
        {details?.pay_card_number && (
          <div>
            <dt className="text-xs text-muted">{t('billing.card')}</dt>
            <dd className="flex items-center gap-2">
              <span className="font-mono tabular-nums">{details.pay_card_number}</span>
              <CopyButton text={details.pay_card_number.replace(/\s/g, '')} />
            </dd>
            {details.pay_card_holder && <dd className="text-xs text-muted">{details.pay_card_holder}</dd>}
          </div>
        )}
        {details?.pay_details && (
          <div className="sm:col-span-2">
            <dt className="text-xs text-muted">{t('billing.bank_details')}</dt>
            <dd className="whitespace-pre-wrap">{details.pay_details}</dd>
          </div>
        )}
      </dl>
      {!submitted && (
        <ol className="list-decimal space-y-1 pl-5 text-muted">
          <li>{t('billing.step_pay')}</li>
          <li>{t('billing.step_reference', { ref: request.reference })}</li>
          <li>{t('billing.step_receipt')}</li>
        </ol>
      )}
      {error && <Alert tone="error">{error}</Alert>}
      <div className="flex flex-col gap-2">
        <label className="text-xs text-muted" htmlFor={`receipt-${request.id}`}>
          {submitted ? t('billing.replace_receipt') : t('billing.receipt')}
        </label>
        <input
          id={`receipt-${request.id}`}
          type="file"
          accept="image/jpeg,image/png,image/webp,application/pdf"
          className="text-sm file:mr-3 file:rounded-lg file:border file:border-line file:bg-field file:px-3 file:py-1.5 file:text-sm file:text-fg"
          onChange={(event) => setFile(event.target.files?.[0] ?? null)}
        />
        <Input
          label={t('billing.note')}
          placeholder={t('billing.note_placeholder')}
          maxLength={300}
          value={note}
          onChange={(event) => setNote(event.target.value)}
        />
      </div>
      <div className="flex flex-wrap gap-2">
        <Button disabled={!file} loading={upload.isPending} onClick={() => upload.mutate()}>
          {t('billing.send_receipt')}
        </Button>
        {!submitted && (
          <Button variant="ghost" loading={cancelling} onClick={onCancel}>
            {t('billing.cancel')}
          </Button>
        )}
      </div>
    </div>
  )
}

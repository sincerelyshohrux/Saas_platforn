import { useMutation, useQuery } from '@tanstack/react-query'
import { useState } from 'react'
import { useTranslation } from 'react-i18next'

import {
  getOrderDraftState,
  parseOrderDraft,
  type DraftCustomer,
  type DraftProduct,
  type OrderDraft,
} from '@/features/assistant/api'
import { toApiError } from '@/shared/api/errors'
import { errorMessage } from '@/shared/i18n'
import { Alert } from '@/shared/ui/Alert'
import { Button } from '@/shared/ui/Button'
import { cn } from '@/shared/ui/cn'
import { IconSparkle } from '@/shared/ui/icons'
import { formatMoney } from '@/shared/utils/money'
import { formatQuantity } from '@/shared/utils/quantity'

export interface AppliedDraft {
  customer: DraftCustomer | null
  items: { product: DraftProduct; quantity: string }[]
  payment: OrderDraft['payment']
  paidAmount: string
}

interface Props {
  onApply: (draft: AppliedDraft) => void
}

/**
 * "Alijonga 10 qop un, 5 ta yog', nasiyaga" → the AI splits the sentence, the server matches it to this
 * shop's customers and products, and the agent checks the result before it goes into the cart.
 */
export function OrderDraftBox({ onApply }: Props) {
  const { t } = useTranslation()
  const state = useQuery({
    queryKey: ['assistant', 'order-draft'],
    queryFn: getOrderDraftState,
    staleTime: 60_000,
  })
  const [text, setText] = useState('')
  const [draft, setDraft] = useState<OrderDraft | null>(null)
  const [customerId, setCustomerId] = useState<string | null>(null)
  const [picks, setPicks] = useState<(string | null)[]>([])
  const [error, setError] = useState<string | null>(null)

  const parse = useMutation({
    mutationFn: parseOrderDraft,
    onMutate: () => setError(null),
    onSuccess: (result) => {
      setDraft(result)
      setCustomerId(result.customer.match?.id ?? null)
      setPicks(result.items.map((item) => item.match?.id ?? null))
    },
    onError: (cause) => {
      const apiError = toApiError(cause)
      setError(Object.values(apiError.fields).flat()[0] ?? errorMessage(apiError.code, apiError.message))
    },
  })

  if (!state.data?.configured) return null

  const customer = draft
    ? (draft.customer.candidates.find((row) => row.id === customerId) ?? draft.customer.match ?? null)
    : null
  const chosen = draft
    ? draft.items.flatMap((item, index) => {
        const product = item.candidates.find((row) => row.id === picks[index])
        return product && item.quantity ? [{ product, quantity: item.quantity }] : []
      })
    : []

  function apply() {
    if (!draft) return
    onApply({
      customer: customer && customerId ? customer : null,
      items: chosen,
      payment: draft.payment,
      paidAmount: draft.paid_amount,
    })
    setDraft(null)
    setText('')
  }

  return (
    <section className="card flex flex-col gap-3 p-4 sm:p-5" data-testid="order-draft">
      <div className="flex items-center gap-2 text-sm font-semibold">
        <IconSparkle className="text-brand-500" />
        {t('order_draft.title')}
      </div>
      <form
        className="flex flex-col gap-2 sm:flex-row sm:items-end"
        onSubmit={(event) => {
          event.preventDefault()
          if (text.trim().length >= 3) parse.mutate(text.trim())
        }}
      >
        <textarea
          rows={2}
          maxLength={500}
          value={text}
          onChange={(event) => setText(event.target.value)}
          placeholder={t('order_draft.placeholder')}
          aria-label={t('order_draft.title')}
          className="min-h-[3rem] flex-1 resize-y rounded-xl border border-line bg-field p-3 text-sm outline-none focus:border-brand-500"
        />
        <Button type="submit" loading={parse.isPending} disabled={text.trim().length < 3}>
          {t('order_draft.parse')}
        </Button>
      </form>
      {error && <Alert tone="error">{error}</Alert>}

      {draft && (
        <div className="flex flex-col gap-3 rounded-xl border border-line bg-subtle p-3 text-sm">
          <Row label={t('orders.customer')}>
            <Choice
              query={draft.customer.query}
              options={draft.customer.candidates.map((row) => ({
                id: row.id,
                label: row.name,
                hint: row.phone,
              }))}
              value={customerId}
              onChange={setCustomerId}
            />
          </Row>
          {draft.items.map((item, index) => (
            <Row
              key={`${item.query}-${index}`}
              label={item.quantity ? `${formatQuantity(item.quantity)} × «${item.query}»` : `«${item.query}»`}
            >
              {item.quantity ? (
                <Choice
                  query={item.query}
                  options={item.candidates.map((row) => ({
                    id: row.id,
                    label: row.name,
                    hint: `${formatMoney(row.price)} · ${formatQuantity(row.stock)} ${row.unit}`,
                  }))}
                  value={picks[index] ?? null}
                  onChange={(id) => setPicks((list) => list.map((old, i) => (i === index ? id : old)))}
                />
              ) : (
                <span className="text-red-600 dark:text-red-400">{t('order_draft.bad_quantity')}</span>
              )}
            </Row>
          ))}
          {draft.payment !== 'unknown' && (
            <Row label={t('orders.paid')}>
              <span className="font-medium">
                {draft.payment === 'partial'
                  ? formatMoney(draft.paid_amount)
                  : t(`order_draft.payment_${draft.payment}`)}
              </span>
            </Row>
          )}
          <div className="flex flex-wrap items-center justify-between gap-2 border-t border-line pt-3">
            <span className="text-xs text-muted">{t('order_draft.check_hint')}</span>
            <div className="flex gap-2">
              <Button variant="ghost" size="sm" onClick={() => setDraft(null)}>
                {t('common.cancel')}
              </Button>
              <Button size="sm" onClick={apply} disabled={chosen.length === 0 && !customer}>
                {t('order_draft.apply', { count: chosen.length })}
              </Button>
            </div>
          </div>
        </div>
      )}
    </section>
  )
}

function Row({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    <div className="grid gap-1 sm:grid-cols-[180px_minmax(0,1fr)] sm:items-start">
      <span className="text-muted">{label}</span>
      <div>{children}</div>
    </div>
  )
}

interface Option {
  id: string
  label: string
  hint?: string
}

/** The matched record, or chips to pick from when the words fit several (nothing is guessed). */
function Choice({
  query,
  options,
  value,
  onChange,
}: {
  query: string
  options: Option[]
  value: string | null
  onChange: (id: string | null) => void
}) {
  const { t } = useTranslation()
  if (!query) return <span className="text-faint">{t('order_draft.not_said')}</span>
  if (options.length === 0)
    return <span className="text-amber-600 dark:text-amber-400">{t('order_draft.not_found')}</span>
  return (
    <div className="flex flex-col gap-1.5">
      {value === null && (
        <span className="text-xs text-amber-600 dark:text-amber-400">{t('order_draft.pick')}</span>
      )}
      <div className="flex flex-wrap gap-1.5">
        {options.map((option) => (
          <button
            key={option.id}
            type="button"
            onClick={() => onChange(value === option.id ? null : option.id)}
            className={cn(
              'rounded-lg border px-2.5 py-1 text-left text-xs transition',
              value === option.id
                ? 'border-brand-500 bg-brand-500/10 font-semibold'
                : 'border-line bg-surface hover:border-brand-500',
            )}
            aria-pressed={value === option.id}
          >
            {value === option.id && '✓ '}
            {option.label}
            {option.hint && <span className="ml-1 font-normal text-muted">{option.hint}</span>}
          </button>
        ))}
      </div>
    </div>
  )
}

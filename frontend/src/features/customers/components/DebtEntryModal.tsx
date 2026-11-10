import { useState } from 'react'
import { useTranslation } from 'react-i18next'

import { toApiError } from '@/shared/api/errors'
import { useIdempotencyKey } from '@/shared/hooks/useIdempotencyKey'
import { errorMessage } from '@/shared/i18n'
import { Alert } from '@/shared/ui/Alert'
import { Button } from '@/shared/ui/Button'
import { Input } from '@/shared/ui/Input'
import { Modal } from '@/shared/ui/Modal'
import { Segmented } from '@/shared/ui/Segmented'
import { addMoney, compareMoney, formatMoney, parseMoneyInput, subtractMoney } from '@/shared/utils/money'

import { useCreateDebtEntry } from '../hooks'
import type { ManualEntryType } from '../types'

export interface DebtTarget {
  id: string
  name: string
  balance: string
}

/** Write a debt, take a payment or refund cash from an advance — with a live "balance after" preview. */
export function DebtEntryModal({
  target,
  initialType = 'payment',
  onClose,
}: {
  target: DebtTarget | null
  initialType?: ManualEntryType
  onClose: () => void
}) {
  return target ? (
    <DebtEntryForm
      key={`${target.id}-${initialType}`}
      target={target}
      initialType={initialType}
      onClose={onClose}
    />
  ) : null
}

function DebtEntryForm({
  target,
  initialType,
  onClose,
}: {
  target: DebtTarget
  initialType: ManualEntryType
  onClose: () => void
}) {
  const { t } = useTranslation()
  const mutation = useCreateDebtEntry()
  const [key] = useIdempotencyKey()
  const hasAdvance = compareMoney(target.balance, '0') < 0
  const [type, setType] = useState<ManualEntryType>(
    initialType === 'refund' && !hasAdvance ? 'payment' : initialType,
  )
  const [amount, setAmount] = useState('')
  const [note, setNote] = useState('')
  const [amountError, setAmountError] = useState<string | null>(null)
  const [formError, setFormError] = useState<string | null>(null)
  const [confirmOverpay, setConfirmOverpay] = useState(false)

  const parsed = parseMoneyInput(amount)
  const valid = parsed !== null && compareMoney(parsed, '0') > 0
  const after = valid
    ? type === 'payment'
      ? subtractMoney(target.balance, parsed)
      : addMoney(target.balance, parsed)
    : null
  const advance = hasAdvance ? subtractMoney('0', target.balance) : '0.00'
  const overpay =
    type === 'payment' &&
    after !== null &&
    compareMoney(after, '0') < 0 &&
    compareMoney(target.balance, '0') >= 0
  const refundTooBig = type === 'refund' && valid && compareMoney(parsed, advance) > 0

  async function submit() {
    if (!valid) {
      setAmountError(t('customers.v_amount'))
      return
    }
    if (refundTooBig) {
      setAmountError(t('customers.refund_max', { amount: formatMoney(advance) }))
      return
    }
    if (overpay && !confirmOverpay) {
      setConfirmOverpay(true)
      return
    }
    setAmountError(null)
    setFormError(null)
    try {
      await mutation.mutateAsync({
        input: { customer_id: target.id, type, amount: parsed, note: note.trim() || undefined },
        key,
      })
      onClose()
    } catch (error) {
      const apiError = toApiError(error)
      if (apiError.fields.amount) setAmountError(apiError.fields.amount.join(' '))
      else setFormError(errorMessage(apiError.code, apiError.message))
    }
  }

  const options = [
    { value: 'payment' as const, label: t('customers.type_payment') },
    { value: 'debt' as const, label: t('customers.type_debt') },
    ...(hasAdvance ? [{ value: 'refund' as const, label: t('customers.type_refund') }] : []),
  ]

  return (
    <Modal
      open
      title={t('customers.entry_title', { name: target.name })}
      onClose={onClose}
      dismissible={!mutation.isPending}
      footer={
        <>
          <Button variant="secondary" onClick={onClose} disabled={mutation.isPending}>
            {t('common.cancel')}
          </Button>
          <Button type="submit" form="debt-entry-form" loading={mutation.isPending}>
            {confirmOverpay ? t('customers.confirm_advance') : t('common.save')}
          </Button>
        </>
      }
    >
      <form
        id="debt-entry-form"
        className="flex flex-col gap-4"
        noValidate
        onSubmit={(event) => {
          event.preventDefault()
          void submit()
        }}
      >
        {formError && <Alert tone="error">{formError}</Alert>}
        <Segmented
          label={t('customers.entry_type')}
          value={type}
          onChange={(value) => {
            setType(value)
            setConfirmOverpay(false)
            setAmountError(null)
          }}
          options={options}
        />
        <p className="text-xs text-muted">{t(`customers.type_${type}_hint`)}</p>
        <Input
          label={t('customers.amount')}
          inputMode="decimal"
          placeholder="0"
          autoFocus
          value={amount}
          onChange={(event) => {
            setAmount(event.target.value)
            setAmountError(null)
            setConfirmOverpay(false)
          }}
          error={amountError ?? undefined}
        />
        <Input
          label={`${t('stock.note')} (${t('common.optional')})`}
          value={note}
          maxLength={300}
          onChange={(event) => setNote(event.target.value)}
        />
        <dl className="grid grid-cols-2 gap-3 rounded-xl border border-line bg-subtle p-3 text-sm">
          <div>
            <dt className="text-xs text-muted">{t('customers.balance_now')}</dt>
            <dd className="font-semibold tabular-nums">{describe(target.balance)}</dd>
          </div>
          <div>
            <dt className="text-xs text-muted">{t('customers.balance_after')}</dt>
            <dd className="font-semibold tabular-nums">{after ? describe(after) : '—'}</dd>
          </div>
        </dl>
        {confirmOverpay && after && (
          <Alert tone="warning">
            {t('customers.overpay_warning', { amount: formatMoney(subtractMoney('0', after)) })}
          </Alert>
        )}
      </form>
    </Modal>
  )

  function describe(balance: string): string {
    const sign = compareMoney(balance, '0')
    if (sign === 0) return t('customers.settled')
    if (sign > 0) return `${t('customers.debt')}: ${formatMoney(balance)}`
    return `${t('customers.advance')}: ${formatMoney(subtractMoney('0', balance))}`
  }
}

import { useState } from 'react'
import { useTranslation } from 'react-i18next'

import { toApiError } from '@/shared/api/errors'
import { useDebouncedKey } from '@/shared/hooks/useDebounce'
import { useIdempotencyKey } from '@/shared/hooks/useIdempotencyKey'
import { errorMessage } from '@/shared/i18n'
import { Alert } from '@/shared/ui/Alert'
import { Button } from '@/shared/ui/Button'
import { Input } from '@/shared/ui/Input'
import { Modal } from '@/shared/ui/Modal'
import { Segmented } from '@/shared/ui/Segmented'
import { formatMoney, subtractMoney } from '@/shared/utils/money'
import { formatQuantity, parseQuantityInput } from '@/shared/utils/quantity'

import { fromMilli, toMilli } from '@/features/bonuses/utils'

import { useCreateReturn, useReturnPreview } from '../hooks'
import type { ExcessMode, OrderDetail } from '../types'

/** Partial return of a delivered order; excess bonus must be brought back or paid for. */
export function ReturnModal({ order, onClose }: { order: OrderDetail; onClose: () => void }) {
  const { t } = useTranslation()
  const [quantities, setQuantities] = useState<Record<string, string>>({})
  const [modes, setModes] = useState<Record<string, ExcessMode>>({})
  const [reason, setReason] = useState('')
  const [error, setError] = useState<string | null>(null)
  const [key] = useIdempotencyKey()
  const mutation = useCreateReturn()
  const lines = order.items.filter((item) => !item.is_bonus)
  const items = lines.flatMap((item) => {
    const qty = parseQuantityInput(quantities[item.id] ?? '', item.unit)
    return qty ? [{ order_item_id: item.id, quantity: qty }] : []
  })
  const debounced = useDebouncedKey(items, 300).value
  const preview = useReturnPreview(order.id, debounced)
  const excess = preview.data?.excess_bonus ?? []
  const charged = excess.reduce(
    (sum, row) => (modes[row.product_id] === 'charge' ? subtractMoney(sum, `-${row.charge_value}`) : sum),
    '0.00',
  )
  const value = preview.data?.value ?? '0.00'
  const ready = items.length > 0 && excess.every((row) => modes[row.product_id]) && !preview.isError

  async function submit() {
    setError(null)
    try {
      await mutation.mutateAsync({
        id: order.id,
        key,
        input: {
          items,
          excess_bonus: excess.map((row) => ({
            product_id: row.product_id,
            mode: modes[row.product_id] ?? 'return',
          })),
          reason: reason.trim(),
        },
      })
      onClose()
    } catch (err) {
      const apiError = toApiError(err)
      setError(
        Object.values(apiError.fields).flat().join(' ') || errorMessage(apiError.code, apiError.message),
      )
    }
  }

  const previewError = preview.error ? Object.values(toApiError(preview.error).fields).flat().join(' ') : null

  return (
    <Modal
      open
      size="lg"
      title={t('orders.return_title', { number: order.number })}
      onClose={onClose}
      dismissible={!mutation.isPending}
      footer={
        <>
          <Button variant="secondary" onClick={onClose} disabled={mutation.isPending}>
            {t('common.cancel')}
          </Button>
          <Button onClick={() => void submit()} disabled={!ready} loading={mutation.isPending}>
            {t('orders.return_submit')}
          </Button>
        </>
      }
    >
      <div className="flex flex-col gap-4 text-sm">
        {(error || previewError) && <Alert tone="error">{error ?? previewError}</Alert>}
        <table className="w-full text-left">
          <thead className="table-head">
            <tr>
              <th className="px-3 py-2">{' '}</th>
              <th className="px-3 py-2 text-right">{t('orders.can_return')}</th>
              <th className="w-32 px-3 py-2">{t('orders.return_qty')}</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-line">
            {lines.map((item) => {
              const left = toMilli(item.quantity) - toMilli(item.returned_quantity)
              const raw = quantities[item.id] ?? ''
              const invalid = raw !== '' && parseQuantityInput(raw, item.unit) === null
              return (
                <tr key={item.id}>
                  <td className="px-3 py-2">
                    <p className="font-medium">{item.product_name}</p>
                    <p className="text-xs text-faint">{formatMoney(item.unit_price)}</p>
                  </td>
                  <td className="px-3 py-2 text-right tabular-nums">
                    {formatQuantity(fromMilli(left), item.unit)}
                  </td>
                  <td className="px-3 py-2">
                    <Input
                      aria-label={t('orders.quantity_for', { name: item.product_name })}
                      inputMode="decimal"
                      value={raw}
                      disabled={left <= 0}
                      error={invalid ? t('orders.v_quantity') : undefined}
                      onChange={(event) => setQuantities({ ...quantities, [item.id]: event.target.value })}
                    />
                  </td>
                </tr>
              )
            })}
          </tbody>
        </table>

        {excess.length > 0 && (
          <section className="flex flex-col gap-2 rounded-xl border border-amber-500/30 bg-amber-500/8 p-3">
            <p className="font-medium">{t('orders.excess_title')}</p>
            <p className="text-xs text-muted">{t('orders.excess_hint')}</p>
            {excess.map((row) => (
              <div key={row.product_id} className="flex flex-wrap items-center justify-between gap-2">
                <span>
                  {row.product_name}: <b>{formatQuantity(row.quantity)}</b> {t('orders.bonus')}
                </span>
                <Segmented
                  label={row.product_name}
                  value={modes[row.product_id] ?? ('' as ExcessMode)}
                  onChange={(mode) => setModes({ ...modes, [row.product_id]: mode })}
                  options={[
                    { value: 'return', label: t('orders.excess_return') },
                    {
                      value: 'charge',
                      label: t('orders.excess_charge', { amount: formatMoney(row.charge_value) }),
                    },
                  ]}
                />
              </div>
            ))}
          </section>
        )}

        <Input
          label={t('orders.return_reason')}
          value={reason}
          maxLength={300}
          onChange={(e) => setReason(e.target.value)}
        />
        <dl className="grid grid-cols-2 gap-1 rounded-xl bg-subtle p-3">
          <dt className="text-muted">{t('orders.return_value')}</dt>
          <dd className="text-right tabular-nums">{formatMoney(value)}</dd>
          <dt className="text-muted">{t('orders.return_charged')}</dt>
          <dd className="text-right tabular-nums">{formatMoney(charged)}</dd>
          <dt className="font-semibold">{t('orders.return_credit')}</dt>
          <dd className="text-right font-semibold tabular-nums" data-testid="return-credit">
            {formatMoney(subtractMoney(value, charged))}
          </dd>
        </dl>
      </div>
    </Modal>
  )
}

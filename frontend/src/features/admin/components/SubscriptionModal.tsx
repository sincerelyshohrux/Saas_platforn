import { useState } from 'react'
import { useTranslation } from 'react-i18next'

import { toApiError } from '@/shared/api/errors'
import { errorMessage } from '@/shared/i18n'
import { Alert } from '@/shared/ui/Alert'
import { Badge } from '@/shared/ui/Badge'
import { Button } from '@/shared/ui/Button'
import { cn } from '@/shared/ui/cn'
import { Input } from '@/shared/ui/Input'
import { Modal } from '@/shared/ui/Modal'
import { Segmented } from '@/shared/ui/Segmented'
import { Select } from '@/shared/ui/Select'
import { formatDate } from '@/shared/utils/date'
import { compareMoney, formatMoney, parseMoneyInput } from '@/shared/utils/money'

import { useExtendSubscription, useGiftDays, usePricing } from '../hooks'
import { previewGiftEnd, previewNewEnd } from '../subscription'
import type { ExtendPeriod, PaymentMethod, Shop } from '../types'

const PERIODS: readonly ExtendPeriod[] = ['1m', '3m', '6m', '1y', 'unlimited']
const METHODS: readonly PaymentMethod[] = ['cash', 'card', 'transfer', 'other']
const GIFT_PRESETS = [7, 15, 30] as const

export function SubscriptionModal({ shop, onClose }: { shop: Shop | null; onClose: () => void }) {
  return shop ? <SubscriptionForm key={shop.id} shop={shop} onClose={onClose} /> : null
}

function SubscriptionForm({ shop, onClose }: { shop: Shop; onClose: () => void }) {
  const { t } = useTranslation()
  const extend = useExtendSubscription()
  const gift = useGiftDays()
  const pricing = usePricing()
  const [mode, setMode] = useState<'pay' | 'gift'>('pay')
  const [period, setPeriod] = useState<ExtendPeriod>('1m')
  const [amount, setAmount] = useState('')
  const [method, setMethod] = useState<PaymentMethod | ''>('')
  const [note, setNote] = useState('')
  const [days, setDays] = useState('15')
  const [amountError, setAmountError] = useState<string | null>(null)
  const [formError, setFormError] = useState<string | null>(null)
  const pending = extend.isPending || gift.isPending

  const quote = pricing.data?.quotes.find((item) => item.period === period)
  const priced = quote !== undefined && compareMoney(quote.list_price, '0') > 0
  const giftDays = /^\d+$/.test(days.trim()) ? Number(days.trim()) : NaN
  const giftValid = giftDays >= 1 && giftDays <= 365
  const newEnd =
    mode === 'pay'
      ? previewNewEnd(shop.plan_expires_at, period)
      : previewGiftEnd(shop.plan_expires_at, giftDays || 0)
  const describe = (iso: string | null) =>
    iso ? t('shops.sub_until', { date: formatDate(iso) }) : t('shops.sub_unlimited')

  function fail(error: unknown) {
    const apiError = toApiError(error)
    setFormError(Object.values(apiError.fields).flat()[0] ?? errorMessage(apiError.code, apiError.message))
  }

  async function submit() {
    setFormError(null)
    if (mode === 'gift') {
      if (!giftValid) return
      try {
        await gift.mutateAsync({ id: shop.id, input: { days: giftDays, note: note.trim() || undefined } })
        onClose()
      } catch (error) {
        fail(error)
      }
      return
    }
    // Empty amount: the server applies the price list (with discount); unlimited without a price → 0.
    const parsedAmount = amount.trim() === '' ? undefined : parseMoneyInput(amount)
    if (parsedAmount === null) {
      setAmountError(t('shops.sub_amount_invalid'))
      return
    }
    setAmountError(null)
    try {
      await extend.mutateAsync({
        id: shop.id,
        input: { period, amount: parsedAmount, method: method || undefined, note: note.trim() || undefined },
      })
      onClose()
    } catch (error) {
      fail(error)
    }
  }

  return (
    <Modal
      open
      title={`${t('shops.sub_title')}: ${shop.name}`}
      onClose={onClose}
      dismissible={!pending}
      footer={
        <>
          <Button variant="secondary" onClick={onClose} disabled={pending}>
            {t('common.cancel')}
          </Button>
          <Button
            onClick={() => void submit()}
            loading={pending}
            disabled={mode === 'gift' && (!giftValid || shop.plan_expires_at === null)}
          >
            {mode === 'pay' ? t('shops.sub_submit') : t('shops.gift_submit')}
          </Button>
        </>
      }
    >
      <div className="flex flex-col gap-4">
        {formError && <Alert tone="error">{formError}</Alert>}
        <Segmented
          label={t('shops.sub_title')}
          value={mode}
          onChange={(value) => {
            setMode(value)
            setFormError(null)
          }}
          options={[
            { value: 'pay', label: t('shops.mode_pay') },
            { value: 'gift', label: t('shops.mode_gift') },
          ]}
        />
        <dl className="grid grid-cols-2 gap-3 rounded-lg bg-subtle p-3 text-sm">
          <div>
            <dt className="text-muted">{t('shops.sub_current')}</dt>
            <dd className="font-medium">{describe(shop.plan_expires_at)}</dd>
          </div>
          <div>
            <dt className="text-muted">{t('shops.sub_new')}</dt>
            <dd className="font-semibold text-brand-700 dark:text-brand-300" data-testid="sub-new-end">
              {mode === 'gift' && !giftValid ? '—' : describe(newEnd)}
            </dd>
          </div>
        </dl>

        {mode === 'pay' ? (
          <>
            <fieldset>
              <legend className="mb-2 text-sm font-medium text-fg">{t('shops.sub_period')}</legend>
              <div className="grid grid-cols-2 gap-2 sm:grid-cols-5" role="radiogroup">
                {PERIODS.map((value) => {
                  const offer = pricing.data?.quotes.find((item) => item.period === value)
                  const discount = offer ? Number(offer.discount_percent) : 0
                  return (
                    <button
                      key={value}
                      type="button"
                      role="radio"
                      aria-checked={period === value}
                      onClick={() => {
                        setPeriod(value)
                        setAmount('')
                      }}
                      className={cn(
                        'flex h-12 flex-col items-center justify-center rounded-lg border text-sm font-medium whitespace-nowrap',
                        period === value
                          ? 'border-brand-600 bg-brand-500/15 text-brand-700 dark:text-brand-300'
                          : 'border-line hover:bg-subtle',
                      )}
                    >
                      {t(`shops.period_${value}`)}
                      {discount > 0 && (
                        <span className="text-[10px] font-semibold text-emerald-600 dark:text-emerald-400">
                          −{String(discount).replace('.', ',')}%
                        </span>
                      )}
                    </button>
                  )
                })}
              </div>
              <p className="mt-2 text-xs text-muted">{t('shops.sub_rule')}</p>
            </fieldset>

            {priced && quote && (
              <dl
                className="grid grid-cols-3 gap-2 rounded-lg border border-line p-3 text-sm"
                data-testid="sub-quote"
              >
                <div>
                  <dt className="text-xs text-muted">{t('pricing.list_price')}</dt>
                  <dd className="tabular-nums">{formatMoney(quote.list_price)}</dd>
                </div>
                <div>
                  <dt className="text-xs text-muted">{t('pricing.discount')}</dt>
                  <dd className="text-emerald-600 tabular-nums dark:text-emerald-400">
                    {compareMoney(quote.discount_amount, '0') > 0
                      ? `−${formatMoney(quote.discount_amount)}`
                      : '—'}
                  </dd>
                </div>
                <div>
                  <dt className="text-xs text-muted">{t('pricing.to_pay')}</dt>
                  <dd className="font-semibold tabular-nums">{formatMoney(quote.price)}</dd>
                </div>
              </dl>
            )}

            <div className="grid gap-4 sm:grid-cols-2">
              <Input
                label={t('shops.sub_amount')}
                inputMode="decimal"
                placeholder={priced && quote ? formatMoney(quote.price) : '0'}
                hint={priced ? t('shops.sub_amount_hint') : undefined}
                value={amount}
                onChange={(event) => setAmount(event.target.value)}
                error={amountError ?? undefined}
              />
              <Select
                label={t('shops.sub_method')}
                placeholder={t('shops.sub_method_none')}
                options={METHODS.map((value) => ({ value, label: t(`shops.method_${value}`) }))}
                value={method}
                onChange={(event) => setMethod(event.target.value as PaymentMethod | '')}
              />
            </div>
          </>
        ) : shop.plan_expires_at === null ? (
          <Alert tone="info">{t('shops.gift_unlimited')}</Alert>
        ) : (
          <div className="flex flex-col gap-2">
            <div className="flex flex-wrap gap-2">
              {GIFT_PRESETS.map((value) => (
                <button
                  key={value}
                  type="button"
                  onClick={() => setDays(String(value))}
                  className={cn(
                    'rounded-full border px-3 py-1 text-xs font-medium',
                    days === String(value)
                      ? 'border-brand-500 bg-brand-500/12 text-brand-700 dark:text-brand-300'
                      : 'border-line text-muted hover:text-fg',
                  )}
                >
                  <Badge tone="success">+{value}</Badge> {t('shops.gift_days_unit')}
                </button>
              ))}
            </div>
            <Input
              label={t('shops.gift_days')}
              inputMode="numeric"
              value={days}
              onChange={(event) => setDays(event.target.value)}
              error={days && !giftValid ? t('shops.gift_days_invalid') : undefined}
            />
            <p className="text-xs text-muted">{t('shops.gift_hint')}</p>
          </div>
        )}

        <Input
          label={t('shops.sub_note')}
          value={note}
          maxLength={300}
          onChange={(event) => setNote(event.target.value)}
        />
      </div>
    </Modal>
  )
}

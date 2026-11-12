import { useState } from 'react'
import { useTranslation } from 'react-i18next'

import { toApiError } from '@/shared/api/errors'
import { errorMessage } from '@/shared/i18n'
import { Alert } from '@/shared/ui/Alert'
import { Button } from '@/shared/ui/Button'
import { Input } from '@/shared/ui/Input'
import { PageHeader, Panel } from '@/shared/ui/PageHeader'
import { Skeleton } from '@/shared/ui/Skeleton'
import { formatMoney, parseMoneyInput } from '@/shared/utils/money'

import { usePricing, useUpdatePricing } from '../hooks'
import { quotePrice } from '../pricing'
import type { Pricing, PricedPeriod } from '../types'

const DISCOUNTS = [
  { period: '3m', field: 'discount_3m' },
  { period: '6m', field: 'discount_6m' },
  { period: '1y', field: 'discount_1y' },
] as const

/** "12.50" → "12,5" */
function formatPercent(value: string): string {
  return String(Number(value)).replace('.', ',')
}

function parsePercent(value: string): string | null {
  const text = value.trim().replace(',', '.')
  if (!/^\d{1,2}(\.\d{1,2})?$/.test(text) || Number(text) > 90) return null
  return text
}

/** Super admin: monthly price and the discount for paying 3 / 6 / 12 months at once. */
export default function PricingPage() {
  const { t } = useTranslation()
  const pricing = usePricing()
  return (
    <div className="flex flex-col gap-6">
      <PageHeader title={t('pricing.title')} subtitle={t('pricing.subtitle')} />
      {pricing.isError ? (
        <Alert tone="error">{t('common.load_error')}</Alert>
      ) : pricing.isPending ? (
        <Skeleton className="h-64" />
      ) : (
        <PricingForm pricing={pricing.data} />
      )}
    </div>
  )
}

function PricingForm({ pricing }: { pricing: Pricing }) {
  const { t } = useTranslation()
  const mutation = useUpdatePricing()
  const strip = (value: string) => value.replace(/\.00$/, '')
  const [monthly, setMonthly] = useState(strip(pricing.monthly_price))
  const [discounts, setDiscounts] = useState<Record<string, string>>({
    discount_3m: strip(pricing.discount_3m),
    discount_6m: strip(pricing.discount_6m),
    discount_1y: strip(pricing.discount_1y),
  })
  const [notice, setNotice] = useState<{ tone: 'success' | 'error'; text: string } | null>(null)

  const monthlyValue = parseMoneyInput(monthly)
  const parsed = Object.fromEntries(
    Object.entries(discounts).map(([key, value]) => [key, parsePercent(value)]),
  )
  const valid = monthlyValue !== null && Object.values(parsed).every((value) => value !== null)
  const rows: Array<{ period: PricedPeriod; percent: string }> = [
    { period: '1m', percent: '0' },
    ...DISCOUNTS.map((item) => ({ period: item.period, percent: parsed[item.field] ?? '0' })),
  ]

  async function save() {
    if (!valid || monthlyValue === null) return
    setNotice(null)
    try {
      await mutation.mutateAsync({
        monthly_price: monthlyValue,
        discount_3m: parsed.discount_3m ?? '0',
        discount_6m: parsed.discount_6m ?? '0',
        discount_1y: parsed.discount_1y ?? '0',
      })
      setNotice({ tone: 'success', text: t('settings.saved') })
    } catch (error) {
      const apiError = toApiError(error)
      setNotice({
        tone: 'error',
        text: Object.values(apiError.fields).flat()[0] ?? errorMessage(apiError.code, apiError.message),
      })
    }
  }

  return (
    <div className="grid gap-4 xl:grid-cols-2">
      <Panel title={t('pricing.form_title')} subtitle={t('pricing.form_subtitle')}>
        <form
          className="flex flex-col gap-4 px-5 pb-5"
          onSubmit={(event) => {
            event.preventDefault()
            void save()
          }}
        >
          {notice && <Alert tone={notice.tone}>{notice.text}</Alert>}
          <Input
            label={t('pricing.monthly_price')}
            inputMode="decimal"
            value={monthly}
            onChange={(event) => setMonthly(event.target.value)}
            error={monthly && monthlyValue === null ? t('shops.sub_amount_invalid') : undefined}
          />
          <div className="grid gap-4 sm:grid-cols-3">
            {DISCOUNTS.map((item) => (
              <Input
                key={item.field}
                label={t('pricing.discount_for', { period: t(`shops.period_${item.period}`) })}
                inputMode="decimal"
                value={discounts[item.field]}
                onChange={(event) => setDiscounts({ ...discounts, [item.field]: event.target.value })}
                error={parsed[item.field] === null ? t('pricing.v_percent') : undefined}
              />
            ))}
          </div>
          <Button type="submit" className="self-start" loading={mutation.isPending} disabled={!valid}>
            {t('common.save')}
          </Button>
        </form>
      </Panel>

      <PaymentDetailsForm pricing={pricing} />

      <Panel title={t('pricing.preview_title')} subtitle={t('pricing.preview_subtitle')}>
        <div className="overflow-x-auto px-2 pb-3">
          <table className="w-full text-left text-sm">
            <thead className="table-head">
              <tr>
                <th className="px-3 py-2">{t('shops.sub_period')}</th>
                <th className="px-3 py-2 text-right">{t('pricing.list_price')}</th>
                <th className="px-3 py-2 text-right">{t('pricing.discount')}</th>
                <th className="px-3 py-2 text-right">{t('pricing.to_pay')}</th>
                <th className="px-3 py-2 text-right">{t('pricing.per_month')}</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-line" data-testid="pricing-preview">
              {rows.map((row) => {
                const offer = quotePrice(monthlyValue ?? '0', row.period, row.percent)
                return (
                  <tr key={row.period}>
                    <td className="px-3 py-2 font-medium">{t(`shops.period_${row.period}`)}</td>
                    <td className="px-3 py-2 text-right text-muted tabular-nums">
                      {formatMoney(offer.listPrice)}
                    </td>
                    <td className="px-3 py-2 text-right text-emerald-600 tabular-nums dark:text-emerald-400">
                      {Number(row.percent) > 0
                        ? `−${formatPercent(row.percent)}% (${formatMoney(offer.discount)})`
                        : '—'}
                    </td>
                    <td className="px-3 py-2 text-right font-semibold tabular-nums">
                      {formatMoney(offer.price)}
                    </td>
                    <td className="px-3 py-2 text-right text-muted tabular-nums">
                      {formatMoney(offer.perMonth)}
                    </td>
                  </tr>
                )
              })}
            </tbody>
          </table>
        </div>
      </Panel>
    </div>
  )
}

/** Where shops send subscription money; shown on every invoice. Empty → shops see "contact the owner". */
function PaymentDetailsForm({ pricing }: { pricing: Pricing }) {
  const { t } = useTranslation()
  const mutation = useUpdatePricing()
  const [card, setCard] = useState(pricing.pay_card_number)
  const [holder, setHolder] = useState(pricing.pay_card_holder)
  const [details, setDetails] = useState(pricing.pay_details)
  const [notice, setNotice] = useState<{ tone: 'success' | 'error'; text: string } | null>(null)
  const enabled =
    Number(pricing.monthly_price) > 0 && Boolean(pricing.pay_card_number || pricing.pay_details.trim())

  async function save() {
    setNotice(null)
    try {
      await mutation.mutateAsync({
        pay_card_number: card,
        pay_card_holder: holder.trim(),
        pay_details: details.trim(),
      })
      setNotice({ tone: 'success', text: t('settings.saved') })
    } catch (error) {
      const apiError = toApiError(error)
      setNotice({
        tone: 'error',
        text: Object.values(apiError.fields).flat()[0] ?? errorMessage(apiError.code, apiError.message),
      })
    }
  }

  return (
    <Panel title={t('billing.details_title')} subtitle={t('billing.details_subtitle')}>
      <form
        className="flex flex-col gap-4 px-5 pb-5"
        data-testid="payment-details-form"
        onSubmit={(event) => {
          event.preventDefault()
          void save()
        }}
      >
        {notice && <Alert tone={notice.tone}>{notice.text}</Alert>}
        <Alert tone={enabled ? 'success' : 'info'}>
          {enabled ? t('billing.online_on') : t('billing.online_off')}
        </Alert>
        <div className="grid gap-4 sm:grid-cols-2">
          <Input
            label={t('billing.card')}
            inputMode="numeric"
            placeholder="8600 0000 0000 0000"
            value={card}
            onChange={(event) => setCard(event.target.value)}
          />
          <Input
            label={t('billing.card_holder')}
            maxLength={100}
            value={holder}
            onChange={(event) => setHolder(event.target.value)}
          />
        </div>
        <label className="flex flex-col gap-1.5 text-sm">
          <span className="font-medium">{t('billing.bank_details')}</span>
          <textarea
            rows={4}
            maxLength={1000}
            className="rounded-xl border border-line bg-field p-3 text-sm outline-none focus:border-brand-500"
            placeholder={t('billing.bank_placeholder')}
            value={details}
            onChange={(event) => setDetails(event.target.value)}
          />
        </label>
        <Button type="submit" className="self-start" loading={mutation.isPending}>
          {t('common.save')}
        </Button>
      </form>
    </Panel>
  )
}

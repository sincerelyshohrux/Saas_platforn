import { useQueryClient } from '@tanstack/react-query'
import { useMemo, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Link, useLocation, useNavigate, useParams } from 'react-router'

import { useAuthStore } from '@/features/auth/store'
import { ProductCombobox } from '@/features/products/components/ProductCombobox'
import { toApiError } from '@/shared/api/errors'
import { useDebouncedKey } from '@/shared/hooks/useDebounce'
import { useIdempotencyKey } from '@/shared/hooks/useIdempotencyKey'
import { errorMessage } from '@/shared/i18n'
import { Alert } from '@/shared/ui/Alert'
import { Badge } from '@/shared/ui/Badge'
import { Button } from '@/shared/ui/Button'
import { cn } from '@/shared/ui/cn'
import { ConfirmDialog } from '@/shared/ui/ConfirmDialog'
import { Input } from '@/shared/ui/Input'
import { PageHeader, Panel } from '@/shared/ui/PageHeader'
import { Skeleton } from '@/shared/ui/Skeleton'
import { openBlobInNewTab } from '@/shared/utils/download'
import {
  addMoney,
  compareMoney,
  formatMoney,
  multiplyMoney,
  parseMoneyInput,
  subtractMoney,
} from '@/shared/utils/money'
import { formatQuantity, isPositiveQuantity, parseQuantityInput, type Unit } from '@/shared/utils/quantity'

import { getReceipt } from '../api'
import { CustomerPicker, type PickedCustomer } from '../components/CustomerPicker'
import { OrderDraftBox, type AppliedDraft } from '../components/OrderDraftBox'
import { ProductBrowser } from '../components/ProductBrowser'
import { useCreateOrder, useEditOrder, useOrder, useOrderPreview } from '../hooks'
import { queueDraft } from '../offlineSync'
import type { OrderDetail } from '../types'

interface CartRow {
  productId: string
  code: string
  name: string
  unit: Unit
  price: string
  quantity: string
}

/** Create (/shop/orders/new) or edit a `new` order (/shop/orders/:orderId/edit). */
export default function OrderFormPage() {
  const { orderId } = useParams()
  const existing = useOrder(orderId ?? null)
  const { t } = useTranslation()
  if (orderId && existing.isPending) return <Skeleton className="h-96" />
  if (orderId && (existing.isError || !existing.data))
    return <Alert tone="error">{t('common.load_error')}</Alert>
  if (existing.data && existing.data.status !== 'new') {
    return <Alert tone="warning">{t('orders.not_editable')}</Alert>
  }
  return <OrderForm key={orderId ?? 'new'} order={existing.data ?? null} />
}

function OrderForm({ order }: { order: OrderDetail | null }) {
  const { t } = useTranslation()
  const navigate = useNavigate()
  const location = useLocation()
  const isAdmin = useAuthStore((state) => state.user?.role === 'SHOP_ADMIN')
  const userId = useAuthStore((state) => state.user?.id ?? '')
  const queryClient = useQueryClient()
  const prefill = (location.state as { customer?: PickedCustomer } | null)?.customer ?? null
  const [customer, setCustomer] = useState<PickedCustomer | null>(
    order ? { ...order.customer, balance: order.customer_balance ?? undefined } : prefill,
  )
  const [rows, setRows] = useState<CartRow[]>(
    order
      ? order.items
          .filter((item) => !item.is_bonus)
          .map((item) => ({
            productId: item.product_id,
            code: item.product_code,
            name: item.product_name,
            unit: item.unit,
            price: item.unit_price,
            quantity: formatQuantity(item.quantity).replace(',', '.'),
          }))
      : [],
  )
  const [paid, setPaid] = useState(order ? order.paid_amount.replace(/\.00$/, '') : '')
  const [comment, setComment] = useState(order?.comment ?? '')
  const [pickerKey, setPickerKey] = useState(0)
  const [errors, setErrors] = useState<{ customer?: string; paid?: string; items?: string[] }>({})
  const [formError, setFormError] = useState<string | null>(null)
  const [done, setDone] = useState<OrderDetail | null>(null)
  const [queued, setQueued] = useState<string | null>(null)
  const [confirmOverLimit, setConfirmOverLimit] = useState(false)
  const [key, renewKey] = useIdempotencyKey()
  const create = useCreateOrder()
  const edit = useEditOrder()
  const pending = create.isPending || edit.isPending

  const validItems = useMemo(
    () =>
      rows.flatMap((row) => {
        const quantity = parseQuantityInput(row.quantity, row.unit)
        return quantity ? [{ product_id: row.productId, quantity }] : []
      }),
    [rows],
  )
  const debouncedItems = useDebouncedKey(validItems, 300).value
  const preview = useOrderPreview(customer?.id ?? null, debouncedItems)
  const lines = new Map((preview.data?.lines ?? []).map((line) => [line.product_id, line]))
  // No connection (agents): totals are estimated locally; the server recomputes prices and bonus on send.
  const offline = !order && !isAdmin && preview.isError && toApiError(preview.error).status === 0
  const localTotal = rows.reduce((sum, row) => {
    const quantity = parseQuantityInput(row.quantity, row.unit)
    return quantity ? addMoney(sum, multiplyMoney(row.price, quantity)) : sum
  }, '0.00')
  const total = preview.data?.total ?? (offline ? localTotal : '0.00')
  const paidValue = paid.trim() === '' ? '0.00' : parseMoneyInput(paid)
  const debt = paidValue ? subtractMoney(total, paidValue) : null
  const baseBalance = order
    ? // the current balance already contains this order: take it out before adding the new figures
      addMoney(subtractMoney(order.customer_balance ?? order.new_balance, order.total), order.paid_amount)
    : (preview.data?.customer_balance ?? customer?.balance ?? null)
  const newBalance = baseBalance !== null && debt !== null ? addMoney(baseBalance, debt) : null
  const creditLimit = preview.data?.customer_credit_limit ?? null
  // Only a growing debt counts: paying down an old one is always allowed.
  const overLimit =
    creditLimit !== null &&
    newBalance !== null &&
    baseBalance !== null &&
    compareMoney(newBalance, creditLimit) > 0 &&
    compareMoney(newBalance, baseBalance) > 0
  const hasShortage = (preview.data?.lines ?? []).some((line) => isPositiveQuantity(line.shortage))
  const quantitiesValid = rows.length > 0 && validItems.length === rows.length

  const previewError = preview.error
    ? (toApiError(preview.error).fields.items?.join(' ') ??
      errorMessage(toApiError(preview.error).code, toApiError(preview.error).message))
    : null

  function addProduct(product: { id: string; code: string; name: string; unit: Unit; price: string }) {
    setRows((current) => {
      const index = current.findIndex((row) => row.productId === product.id)
      if (index >= 0) {
        return current.map((row, i) =>
          i === index ? { ...row, quantity: String((Number(row.quantity) || 0) + 1) } : row,
        )
      }
      return [
        ...current,
        {
          productId: product.id,
          code: product.code,
          name: product.name,
          unit: product.unit,
          price: product.price,
          quantity: '1',
        },
      ]
    })
    setPickerKey((value) => value + 1)
  }

  /** Put an AI-read sentence into the form; the agent still checks and sends it as usual. */
  function applyDraft(draft: AppliedDraft) {
    if (draft.customer) setCustomer(draft.customer)
    const next = rows.map((row) => ({ ...row }))
    for (const { product, quantity } of draft.items) {
      const existing = next.find((row) => row.productId === product.id)
      if (existing) {
        existing.quantity = String((Number(existing.quantity) || 0) + Number(quantity))
      } else {
        next.push({
          productId: product.id,
          code: product.code,
          name: product.name,
          unit: product.unit as Unit,
          price: product.price,
          quantity,
        })
      }
    }
    setRows(next)
    if (draft.payment === 'credit') setPaid('0')
    else if (draft.payment === 'partial') setPaid(draft.paidAmount.replace(/\.00$/, ''))
    else if (draft.payment === 'cash') {
      const sum = next.reduce((total, row) => addMoney(total, multiplyMoney(row.price, row.quantity)), '0.00')
      setPaid(sum.replace(/\.00$/, ''))
    }
    setErrors({})
  }

  async function submit(allowOverLimit = false) {
    const next: typeof errors = {}
    if (!customer) next.customer = t('orders.v_customer')
    if (!quantitiesValid) next.items = [t('orders.v_items')]
    if (paidValue === null) next.paid = t('products.v_price')
    else if (compareMoney(paidValue, total) > 0)
      next.paid = t('orders.v_paid_max', { total: formatMoney(total) })
    setErrors(next)
    if (Object.keys(next).length > 0 || !customer || paidValue === null) return
    if (overLimit && isAdmin && !allowOverLimit) {
      setConfirmOverLimit(true)
      return
    }
    setConfirmOverLimit(false)
    setFormError(null)
    try {
      const input = {
        items: validItems,
        paid_amount: paidValue,
        comment: comment.trim(),
        ...(allowOverLimit ? { allow_over_limit: true } : {}),
      }
      const result = order
        ? await edit.mutateAsync({ id: order.id, input })
        : await create.mutateAsync({ input: { ...input, customer_id: customer.id }, key })
      renewKey()
      if (order) navigate('/shop/orders', { state: { open: order.id } })
      else setDone(result)
    } catch (error) {
      const apiError = toApiError(error)
      if (apiError.code === 'credit_limit_exceeded' && isAdmin && !allowOverLimit) {
        // The preview was stale (e.g. a payment came in meanwhile): ask now.
        setConfirmOverLimit(true)
        return
      }
      if (!order && !isAdmin && apiError.status === 0) {
        // No answer from the server: keep the order on this device with its Idempotency-Key.
        try {
          await queueDraft({
            key,
            userId,
            input: {
              items: validItems,
              paid_amount: paidValue,
              comment: comment.trim(),
              customer_id: customer.id,
            },
            customerName: customer.name,
            total,
          })
          await queryClient.invalidateQueries({ queryKey: ['orders', 'offline'] })
          renewKey()
          setQueued(customer.name)
          return
        } catch {
          setFormError(t('orders.offline_unavailable'))
          return
        }
      }
      setErrors({
        items: apiError.fields.items,
        paid: apiError.fields.paid_amount?.join(' '),
        customer: apiError.fields.customer_id?.join(' '),
      })
      if (!apiError.fields.items && !apiError.fields.paid_amount) {
        setFormError(errorMessage(apiError.code, apiError.message))
      }
    }
  }

  function reset() {
    setDone(null)
    setQueued(null)
    setRows([])
    setPaid('')
    setComment('')
    setCustomer(null)
  }

  if (queued) {
    return (
      <div className="mx-auto flex w-full max-w-lg flex-col gap-4">
        <section className="card flex flex-col gap-4 p-6" data-testid="order-queued">
          <Alert tone="warning">{t('orders.offline_saved', { name: queued })}</Alert>
          <p className="text-sm text-muted">{t('orders.offline_saved_hint')}</p>
          <div className="flex flex-wrap gap-2">
            <Button onClick={reset}>{t('orders.new_another')}</Button>
            <Link to="/shop/orders">
              <Button variant="secondary">{t('orders.to_list')}</Button>
            </Link>
          </div>
        </section>
      </div>
    )
  }

  if (done) {
    return <SuccessPanel order={done} onNew={reset} />
  }

  return (
    <div className="flex flex-col gap-6">
      <PageHeader
        title={order ? t('orders.edit_title', { number: order.number }) : t('orders.new_title')}
        subtitle={t('orders.form_subtitle')}
        actions={
          <Link to="/shop/orders">
            <Button variant="secondary">{t('orders.back')}</Button>
          </Link>
        }
      />
      {offline ? (
        <Alert tone="warning">{t('orders.offline_mode')}</Alert>
      ) : (
        (formError ?? previewError) && <Alert tone="error">{formError ?? previewError}</Alert>
      )}
      {errors.items && errors.items.length > 0 && (
        <Alert tone="error">
          <ul className="list-inside list-disc">
            {errors.items.map((message) => (
              <li key={message}>{message}</li>
            ))}
          </ul>
        </Alert>
      )}

      <div className="grid grid-cols-[minmax(0,1fr)] gap-4 xl:grid-cols-[minmax(0,1fr)_360px]">
        <div className="flex flex-col gap-4">
          {!order && <OrderDraftBox onApply={applyDraft} />}
          {/* z-10: the customer and product dropdowns must open above the cart card below. */}
          <section className="card relative z-10 flex flex-col gap-4 p-4 sm:p-5">
            <CustomerPicker
              selected={customer}
              onSelect={setCustomer}
              error={errors.customer}
              disabled={Boolean(order)}
            />
            <ProductCombobox
              key={pickerKey}
              label={t('orders.add_product')}
              selected={null}
              onSelect={(product) => product && addProduct(product)}
            />
          </section>

          <section className="card overflow-hidden">
            {rows.length === 0 ? (
              <p className="p-6 text-center text-sm text-faint">{t('orders.cart_empty')}</p>
            ) : (
              // Phone: each line is a small card (name and ✕, then quantity, price and sum); sm+: a table.
              <div className="overflow-x-auto">
                <table className="block w-full text-left text-sm sm:table sm:min-w-[640px]">
                  <thead className="table-head hidden sm:table-header-group">
                    <tr>
                      <th className="px-4 py-3">{t('products.col_product')}</th>
                      <th className="w-32 px-4 py-3">{t('orders.quantity')}</th>
                      <th className="px-4 py-3 text-right">{t('products.price')}</th>
                      <th className="px-4 py-3 text-right">{t('orders.sum')}</th>
                      <th className="w-10 px-2 py-3" />
                    </tr>
                  </thead>
                  <tbody className="block divide-y divide-line sm:table-row-group">
                    {rows.map((row, index) => {
                      const line = lines.get(row.productId)
                      const invalid = parseQuantityInput(row.quantity, row.unit) === null
                      const bonus = line && isPositiveQuantity(line.bonus_qty)
                      const short = line && isPositiveQuantity(line.shortage)
                      return (
                        <tr
                          key={row.productId}
                          data-testid="cart-row"
                          className="grid grid-cols-[6rem_minmax(0,1fr)_auto] items-center gap-x-3 gap-y-2 px-4 py-3 sm:table-row sm:p-0"
                        >
                          <td className="col-span-2 sm:px-4 sm:py-2">
                            <p className="font-medium">{row.name}</p>
                            <p className="text-xs text-faint">
                              {row.code}
                              {line && (
                                <>
                                  {' '}
                                  · {t('orders.in_stock', { value: formatQuantity(line.stock, row.unit) })}
                                </>
                              )}
                            </p>
                            <div className="mt-1 flex flex-wrap gap-1">
                              {bonus && (
                                <Badge tone="success">
                                  +{formatQuantity(line.bonus_qty, row.unit)} {t('orders.bonus')}
                                </Badge>
                              )}
                              {short && (
                                <Badge tone="danger">
                                  {t('orders.shortage', { value: formatQuantity(line.shortage, row.unit) })}
                                </Badge>
                              )}
                            </div>
                          </td>
                          <td className="col-start-1 row-start-2 sm:px-4 sm:py-2">
                            <Input
                              aria-label={t('orders.quantity_for', { name: row.name })}
                              inputMode="decimal"
                              value={row.quantity}
                              error={invalid ? t('orders.v_quantity') : undefined}
                              onChange={(event) =>
                                setRows(
                                  rows.map((r, i) =>
                                    i === index ? { ...r, quantity: event.target.value } : r,
                                  ),
                                )
                              }
                            />
                          </td>
                          <td className="col-start-2 row-start-2 min-w-0 truncate text-muted tabular-nums sm:px-4 sm:py-2 sm:text-right sm:text-fg">
                            <span className="sm:hidden">× </span>
                            {formatMoney(row.price)}
                          </td>
                          <td className="col-start-3 row-start-2 text-right font-medium whitespace-nowrap tabular-nums sm:px-4 sm:py-2">
                            {line ? formatMoney(line.line_total) : '—'}
                          </td>
                          <td className="col-start-3 row-start-1 self-start text-right sm:px-2 sm:py-2">
                            <Button
                              variant="ghost"
                              size="sm"
                              aria-label={t('orders.remove_line', { name: row.name })}
                              onClick={() => setRows(rows.filter((_, i) => i !== index))}
                            >
                              ✕
                            </Button>
                          </td>
                        </tr>
                      )
                    })}
                  </tbody>
                </table>
              </div>
            )}
          </section>

          <ProductBrowser
            inCart={new Map(rows.map((row) => [row.productId, row.quantity]))}
            onAdd={addProduct}
          />
        </div>

        <Panel title={t('orders.summary')}>
          <div className="flex flex-col gap-4 px-5 pb-5">
            <dl className="flex flex-col gap-2 text-sm">
              <div className="flex justify-between text-base font-semibold">
                <dt>{t('orders.total')}</dt>
                <dd className="tabular-nums" data-testid="order-total">
                  {formatMoney(total)}
                </dd>
              </div>
            </dl>
            <div className="flex flex-col gap-2">
              <Input
                label={t('orders.paid')}
                inputMode="decimal"
                placeholder="0"
                value={paid}
                onChange={(event) => setPaid(event.target.value)}
                error={errors.paid}
              />
              <div className="flex gap-2">
                <Button size="sm" variant="secondary" onClick={() => setPaid(total.replace(/\.00$/, ''))}>
                  {t('orders.pay_full')}
                </Button>
                <Button size="sm" variant="secondary" onClick={() => setPaid('')}>
                  {t('orders.on_credit')}
                </Button>
              </div>
            </div>
            <dl className="flex flex-col gap-1.5 rounded-xl bg-subtle p-3 text-sm">
              <div className="flex justify-between">
                <dt className="text-muted">{t('orders.this_debt')}</dt>
                <dd className="tabular-nums">{debt ? formatMoney(debt) : '—'}</dd>
              </div>
              {baseBalance !== null && (
                <>
                  <div className="flex justify-between">
                    <dt className="text-muted">{t('orders.previous_balance')}</dt>
                    <dd className="tabular-nums">{formatMoney(baseBalance)}</dd>
                  </div>
                  <div className="flex justify-between font-semibold">
                    <dt>
                      {newBalance && compareMoney(newBalance, '0') < 0
                        ? t('orders.advance')
                        : t('orders.new_balance')}
                    </dt>
                    <dd className="tabular-nums" data-testid="new-balance">
                      {newBalance
                        ? formatMoney(
                            compareMoney(newBalance, '0') < 0 ? subtractMoney('0', newBalance) : newBalance,
                          )
                        : '—'}
                    </dd>
                  </div>
                  {creditLimit !== null && (
                    <div className="flex justify-between">
                      <dt className="text-muted">{t('customers.credit_limit')}</dt>
                      <dd
                        className={cn(
                          'tabular-nums',
                          overLimit && 'font-semibold text-red-600 dark:text-red-400',
                        )}
                      >
                        {formatMoney(creditLimit)}
                      </dd>
                    </div>
                  )}
                </>
              )}
            </dl>
            {overLimit && creditLimit !== null && (
              <Alert tone={isAdmin ? 'warning' : 'error'}>
                {isAdmin
                  ? t('orders.over_limit_admin', { limit: formatMoney(creditLimit) })
                  : t('orders.over_limit_agent', { limit: formatMoney(creditLimit) })}
              </Alert>
            )}
            <Input
              label={t('orders.comment')}
              value={comment}
              maxLength={500}
              onChange={(event) => setComment(event.target.value)}
            />
            {hasShortage && <Alert tone="warning">{t('orders.shortage_hint')}</Alert>}
            <Button
              onClick={() => void submit()}
              loading={pending}
              disabled={hasShortage || rows.length === 0 || (overLimit && !isAdmin)}
            >
              {order ? t('common.save') : t('orders.create')}
            </Button>
            {!isAdmin && <p className="text-xs text-faint">{t('orders.agent_hint')}</p>}
          </div>
        </Panel>
      </div>
      <ConfirmDialog
        open={confirmOverLimit}
        title={t('orders.over_limit_title')}
        confirmLabel={t('orders.over_limit_confirm')}
        pending={pending}
        onConfirm={() => void submit(true)}
        onClose={() => setConfirmOverLimit(false)}
      >
        {t('orders.over_limit_text', {
          limit: formatMoney(creditLimit),
          balance: formatMoney(newBalance),
        })}
      </ConfirmDialog>
    </div>
  )
}

function SuccessPanel({ order, onNew }: { order: OrderDetail; onNew: () => void }) {
  const { t } = useTranslation()
  return (
    <div className="mx-auto flex w-full max-w-lg flex-col gap-4">
      <section className="card flex flex-col gap-4 p-6" data-testid="order-success">
        <Alert tone="success">{t('orders.created', { number: order.number })}</Alert>
        <dl className="grid grid-cols-2 gap-2 text-sm">
          <dt className="text-muted">{t('orders.customer')}</dt>
          <dd className="text-right font-medium">{order.customer.name}</dd>
          <dt className="text-muted">{t('orders.total')}</dt>
          <dd className="text-right font-semibold tabular-nums">{formatMoney(order.total)}</dd>
          <dt className="text-muted">{t('orders.paid')}</dt>
          <dd className="text-right tabular-nums">{formatMoney(order.paid_amount)}</dd>
          <dt className="text-muted">{t('orders.this_debt')}</dt>
          <dd className="text-right tabular-nums">{formatMoney(order.debt_amount)}</dd>
          <dt className="text-muted">{t('orders.previous_balance')}</dt>
          <dd className="text-right tabular-nums">{formatMoney(order.previous_balance)}</dd>
          <dt className="font-semibold">{t('orders.new_balance')}</dt>
          <dd className="text-right font-semibold tabular-nums">{formatMoney(order.new_balance)}</dd>
        </dl>
        <div className="flex flex-wrap gap-2">
          <Button onClick={() => void openBlobInNewTab(() => getReceipt(order.id))}>
            {t('orders.receipt')}
          </Button>
          <Button variant="secondary" onClick={onNew}>
            {t('orders.new_another')}
          </Button>
          <Link to="/shop/orders">
            <Button variant="ghost">{t('orders.to_list')}</Button>
          </Link>
        </div>
      </section>
    </div>
  )
}

import { useId, useState, type KeyboardEvent } from 'react'
import { useTranslation } from 'react-i18next'

import { useCustomers } from '@/features/customers/hooks'
import type { Customer } from '@/features/customers/types'
import { useDebounce } from '@/shared/hooks/useDebounce'
import { cn } from '@/shared/ui/cn'
import { Spinner } from '@/shared/ui/Spinner'
import { compareMoney, formatMoney, subtractMoney } from '@/shared/utils/money'
import { formatPhone } from '@/shared/utils/phone'

export type PickedCustomer = Pick<Customer, 'id' | 'name' | 'phone'> & { balance?: string }

/** Customer autocomplete (name or phone), active customers only. Shows the balance when known. */
export function CustomerPicker({
  selected,
  onSelect,
  error,
  disabled,
}: {
  selected: PickedCustomer | null
  onSelect: (customer: PickedCustomer | null) => void
  error?: string
  disabled?: boolean
}) {
  const { t } = useTranslation()
  const id = useId()
  const [text, setText] = useState('')
  const [open, setOpen] = useState(false)
  const [active, setActive] = useState(0)
  const term = useDebounce(text.trim(), 250)
  const query = useCustomers({ page: 1, page_size: 8, search: term || undefined, is_active: 'true' })
  const results = query.data?.results ?? []

  function choose(customer: Customer) {
    onSelect({ id: customer.id, name: customer.name, phone: customer.phone, balance: customer.balance })
    setText('')
    setOpen(false)
  }

  function onKeyDown(event: KeyboardEvent<HTMLInputElement>) {
    if (event.key === 'ArrowDown') {
      event.preventDefault()
      setOpen(true)
      setActive((index) => (results.length ? (index + 1) % results.length : 0))
    } else if (event.key === 'ArrowUp') {
      event.preventDefault()
      setActive((index) => (results.length ? (index - 1 + results.length) % results.length : 0))
    } else if (event.key === 'Enter') {
      event.preventDefault()
      const customer = results[active]
      if (open && customer) choose(customer)
    } else if (event.key === 'Escape') {
      setOpen(false)
    }
  }

  if (selected) {
    const balance = selected.balance
    const sign = balance ? compareMoney(balance, '0') : 0
    return (
      <div className="flex flex-col gap-1.5">
        <span className="text-xs font-medium text-muted">{t('orders.customer')}</span>
        <div className="flex items-center justify-between gap-3 rounded-xl border border-line bg-field px-3 py-2">
          {/* Debt sits under the phone, not beside it: on a phone screen the row would overflow. */}
          <div className="flex min-w-0 flex-1 flex-col sm:flex-row sm:items-center sm:justify-between sm:gap-3">
            <div className="min-w-0">
              <p className="truncate font-medium" data-testid="picked-customer">
                {selected.name}
              </p>
              <p className="text-xs text-faint">{formatPhone(selected.phone || null)}</p>
            </div>
            {balance !== undefined && (
              <span
                className={cn(
                  'text-xs whitespace-nowrap sm:text-right',
                  sign > 0
                    ? 'text-red-600 dark:text-red-400'
                    : sign < 0
                      ? 'text-emerald-600 dark:text-emerald-400'
                      : 'text-muted',
                )}
              >
                {sign > 0
                  ? t('orders.customer_debt', { amount: formatMoney(balance) })
                  : sign < 0
                    ? t('orders.customer_advance', { amount: formatMoney(subtractMoney('0', balance)) })
                    : t('customers.settled')}
              </span>
            )}
          </div>
          {!disabled && (
            <button
              type="button"
              className="shrink-0 text-xs text-brand-600 hover:underline"
              onClick={() => onSelect(null)}
            >
              {t('orders.change')}
            </button>
          )}
        </div>
      </div>
    )
  }

  return (
    <div className="relative flex flex-col gap-1.5">
      <label htmlFor={id} className="text-xs font-medium text-muted">
        {t('orders.customer')}
      </label>
      <input
        id={id}
        role="combobox"
        aria-expanded={open}
        aria-autocomplete="list"
        autoComplete="off"
        placeholder={t('orders.customer_search')}
        value={text}
        onChange={(event) => {
          setText(event.target.value)
          setActive(0)
          setOpen(true)
        }}
        onFocus={() => setOpen(true)}
        onBlur={() => setTimeout(() => setOpen(false), 120)}
        onKeyDown={onKeyDown}
        className={cn(
          'h-10 rounded-xl border bg-field px-3 text-sm text-fg placeholder:text-faint focus:border-brand-500 focus:ring-2 focus:ring-brand-500/25 focus:outline-none',
          error ? 'border-red-500' : 'border-line',
        )}
      />
      {error && <p className="text-xs text-red-600 dark:text-red-400">{error}</p>}
      {open && (
        <ul
          role="listbox"
          className="absolute top-full z-20 mt-1 max-h-72 w-full overflow-y-auto rounded-xl border border-line bg-surface-strong py-1 shadow-2xl backdrop-blur-xl"
        >
          {query.isFetching && results.length === 0 ? (
            <li className="flex items-center gap-2 px-3 py-2 text-sm text-muted">
              <Spinner className="size-4" /> {t('common.loading')}
            </li>
          ) : results.length === 0 ? (
            <li className="px-3 py-2 text-sm text-muted">{t('orders.customer_none')}</li>
          ) : (
            results.map((customer, index) => (
              <li
                key={customer.id}
                role="option"
                aria-selected={index === active}
                onMouseDown={(event) => event.preventDefault()}
                onClick={() => choose(customer)}
                onMouseEnter={() => setActive(index)}
                className={cn(
                  'flex cursor-pointer items-center justify-between gap-3 px-3 py-2 text-sm',
                  index === active && 'bg-brand-500/15',
                )}
              >
                <span className="min-w-0 truncate font-medium">{customer.name}</span>
                <span className="shrink-0 text-xs text-muted">{formatPhone(customer.phone || null)}</span>
              </li>
            ))
          )}
        </ul>
      )}
    </div>
  )
}

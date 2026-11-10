import { forwardRef, useId, useState, type KeyboardEvent } from 'react'
import { useTranslation } from 'react-i18next'

import { useDebounce } from '@/shared/hooks/useDebounce'
import { cn } from '@/shared/ui/cn'
import { Spinner } from '@/shared/ui/Spinner'
import { formatMoney } from '@/shared/utils/money'
import { formatQuantity } from '@/shared/utils/quantity'

import { useProductSearch } from '../hooks'
import type { ProductSearchResult } from '../types'

/**
 * Product autocomplete (code or name). Accessible combobox/listbox.
 * - debounced 250 ms; results are shown ONLY for the current debounced text, and Enter works only when
 *   the debounced text equals what is typed, so Enter never picks a result of a previous term;
 * - ↑ ↓ Enter; Esc closes the list only (the surrounding modal stays open).
 */
export const ProductCombobox = forwardRef<
  HTMLInputElement,
  {
    label: string
    selected: ProductSearchResult | null
    onSelect: (product: ProductSearchResult | null) => void
    error?: string
    autoFocus?: boolean
  }
>(function ProductCombobox({ label, selected, onSelect, error, autoFocus }, ref) {
  const { t } = useTranslation()
  const id = useId()
  const listId = `${id}-list`
  const [text, setText] = useState(selected ? `${selected.code} ${selected.name}` : '')
  const [open, setOpen] = useState(false)
  const [active, setActive] = useState(0)
  const term = text.trim()
  const debounced = useDebounce(term, 250)
  const search = useProductSearch(selected ? '' : debounced)

  const fresh = debounced === term && !search.isFetching
  const results = fresh ? (search.data ?? []) : []
  const showList = open && !selected && term.length > 0

  function choose(product: ProductSearchResult) {
    onSelect(product)
    setText(`${product.code} ${product.name}`)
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
      if (showList) event.preventDefault() // never submit the form while choosing
      const product = results[active]
      if (showList && fresh && product) choose(product)
    } else if (event.key === 'Escape' && showList) {
      event.preventDefault() // tells the modal not to close
      setOpen(false)
    }
  }

  return (
    <div className="relative flex flex-col gap-1">
      <label htmlFor={id} className="text-sm font-medium text-fg">
        {label}
      </label>
      <input
        ref={ref}
        id={id}
        role="combobox"
        aria-autocomplete="list"
        aria-expanded={showList}
        aria-controls={listId}
        aria-activedescendant={showList && results[active] ? `${listId}-${active}` : undefined}
        aria-invalid={error ? true : undefined}
        autoComplete="off"
        autoFocus={autoFocus}
        spellCheck={false}
        placeholder={t('products.search_code_or_name')}
        value={text}
        onChange={(event) => {
          setText(event.target.value)
          setActive(0)
          setOpen(true)
          if (selected) onSelect(null)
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
      {showList && (
        <ul
          id={listId}
          role="listbox"
          className="absolute top-full z-10 mt-1 max-h-72 w-full overflow-y-auto rounded-xl border border-line bg-surface-strong py-1 shadow-2xl backdrop-blur-xl"
        >
          {!fresh ? (
            <li className="flex items-center gap-2 px-3 py-2 text-sm text-muted">
              <Spinner className="size-4" /> {t('common.loading')}
            </li>
          ) : results.length === 0 ? (
            <li className="px-3 py-2 text-sm text-muted">{t('products.search_empty')}</li>
          ) : (
            results.map((product, index) => (
              <li
                key={product.id}
                id={`${listId}-${index}`}
                role="option"
                aria-selected={index === active}
                onMouseDown={(event) => event.preventDefault()}
                onClick={() => choose(product)}
                onMouseEnter={() => setActive(index)}
                className={cn(
                  'flex cursor-pointer items-center justify-between gap-3 px-3 py-2 text-sm',
                  index === active && 'bg-brand-500/15',
                )}
              >
                <span className="min-w-0">
                  <span className="font-mono text-xs text-muted">{product.code}</span>{' '}
                  <span className="font-medium">{product.name}</span>
                </span>
                <span className="shrink-0 text-xs text-muted">
                  {formatQuantity(product.stock, product.unit)} · {formatMoney(product.price)}
                </span>
              </li>
            ))
          )}
        </ul>
      )}
    </div>
  )
})

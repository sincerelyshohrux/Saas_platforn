import { useQuery } from '@tanstack/react-query'
import { useTranslation } from 'react-i18next'

import { toApiError } from '@/shared/api/errors'
import { useDebouncedKey } from '@/shared/hooks/useDebounce'
import { errorMessage } from '@/shared/i18n'
import { Alert } from '@/shared/ui/Alert'
import { EmptyState } from '@/shared/ui/EmptyState'
import { IconBox, IconLayers } from '@/shared/ui/icons'
import { Skeleton } from '@/shared/ui/Skeleton'
import { formatMoney } from '@/shared/utils/money'
import { formatQuantity, isPositiveQuantity } from '@/shared/utils/quantity'

import { previewCart } from '../api'
import { BottomAction } from '../bridge'
import { useCart } from '../cart'
import { Stepper } from '../components'
import { useNav } from '../nav'

export function CartPage() {
  const { t } = useTranslation()
  const items = useCart((state) => state.items)
  const { comment, setComment, open, go } = useNav()
  const lines = Object.values(items).map((item) => ({ product_id: item.product.id, quantity: item.quantity }))
  const debounced = useDebouncedKey(lines, 400)
  const preview = useQuery({
    queryKey: ['tma', 'preview', debounced.key],
    queryFn: () => previewCart(debounced.value),
    enabled: debounced.value.length > 0,
    placeholderData: (previous) => previous,
  })

  if (lines.length === 0) {
    return (
      <EmptyState
        icon={<IconLayers />}
        title={t('tma.cart_empty')}
        text={t('tma.cart_empty_text')}
        action={
          <button
            type="button"
            className="text-sm font-semibold text-brand-500"
            onClick={() => go('catalog')}
          >
            {t('tma.to_catalog')}
          </button>
        }
      />
    )
  }

  const byId = new Map(preview.data?.lines.map((line) => [line.product_id, line]))
  const anyShort = preview.data?.lines.some((line) => line.short) ?? false

  return (
    <div className="flex flex-col gap-3">
      {preview.isError && (
        <Alert tone="error">
          {(() => {
            const error = toApiError(preview.error)
            return errorMessage(error.code, error.message)
          })()}
        </Alert>
      )}
      {anyShort && <Alert tone="warning">{t('tma.short_warning')}</Alert>}
      <ul className="flex flex-col gap-2">
        {Object.values(items).map(({ product }) => {
          const line = byId.get(product.id)
          return (
            <li key={product.id} className="card flex gap-3 p-2.5" data-testid="tma-cart-line">
              <div className="size-16 shrink-0 overflow-hidden rounded-lg bg-subtle">
                {product.thumbnail_url ? (
                  <img src={product.thumbnail_url} alt="" className="size-full object-cover" />
                ) : (
                  <span className="flex size-full items-center justify-center text-faint">
                    <IconBox size={22} />
                  </span>
                )}
              </div>
              <div className="flex min-w-0 flex-1 flex-col gap-1.5">
                <div className="flex items-start justify-between gap-2">
                  <p className="line-clamp-2 text-sm font-medium">{product.name}</p>
                  <p className="shrink-0 text-sm font-semibold tabular-nums">
                    {line ? formatMoney(line.line_total) : '…'}
                  </p>
                </div>
                <p className="text-xs text-faint">
                  {formatMoney(line?.unit_price ?? product.price)} / {t(`units.${product.unit}`)}
                  {line && isPositiveQuantity(line.bonus_qty) && (
                    <span className="ml-1 text-emerald-600 dark:text-emerald-400">
                      · {t('tma.bonus', { qty: formatQuantity(line.bonus_qty, product.unit) })}
                    </span>
                  )}
                  {line?.short && (
                    <span className="ml-1 text-amber-600 dark:text-amber-400">· {t('tma.short')}</span>
                  )}
                </p>
                <div className="w-40">
                  <Stepper product={product} />
                </div>
              </div>
            </li>
          )
        })}
      </ul>
      <label className="flex flex-col gap-1 text-sm">
        <span className="text-xs text-muted">{t('tma.comment')}</span>
        <textarea
          rows={2}
          maxLength={500}
          className="rounded-xl border border-line bg-field p-3 text-sm outline-none focus:border-brand-500"
          placeholder={t('tma.comment_placeholder')}
          value={comment}
          onChange={(event) => setComment(event.target.value)}
        />
      </label>
      <div className="card flex items-center justify-between p-3">
        <span className="text-sm text-muted">{t('tma.total')}</span>
        {preview.data ? (
          <span className="text-lg font-bold tabular-nums">
            {formatMoney(preview.data.total, { currency: true })}
          </span>
        ) : (
          <Skeleton className="h-6 w-28" />
        )}
      </div>
      <BottomAction
        text={t('tma.checkout')}
        disabled={!preview.data || preview.isError}
        onClick={() => open({ name: 'checkout' })}
      />
    </div>
  )
}

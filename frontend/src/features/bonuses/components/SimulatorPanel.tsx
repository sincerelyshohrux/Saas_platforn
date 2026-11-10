import { useState } from 'react'
import { useTranslation } from 'react-i18next'

import { ProductCombobox } from '@/features/products/components/ProductCombobox'
import type { ProductSearchResult } from '@/features/products/types'
import { useDebounce } from '@/shared/hooks/useDebounce'
import { Alert } from '@/shared/ui/Alert'
import { Input } from '@/shared/ui/Input'
import { Segmented } from '@/shared/ui/Segmented'
import { Spinner } from '@/shared/ui/Spinner'
import { formatQuantity, parseQuantityInput, type Unit } from '@/shared/utils/quantity'

import { useBonusSimulation } from '../hooks'

/** "If a customer buys N of this product, how much bonus do they get?" — uses the real rules. */
export function SimulatorPanel() {
  const { t } = useTranslation()
  const [scope, setScope] = useState<'all' | 'product'>('all')
  const [product, setProduct] = useState<ProductSearchResult | null>(null)
  const [text, setText] = useState('60')
  const unit: Unit = scope === 'product' && product ? product.unit : 'dona'
  const quantity = parseQuantityInput(useDebounce(text, 250), unit)
  const productId = scope === 'product' ? (product?.id ?? null) : null
  const ready = quantity !== null && (scope === 'all' || product !== null)
  const simulation = useBonusSimulation(productId, ready ? quantity : null)
  const result = ready ? simulation.data : undefined

  return (
    <div className="grid gap-6 p-4 sm:p-5 lg:grid-cols-[minmax(0,1fr)_minmax(0,1fr)]">
      <div className="flex flex-col gap-4">
        <p className="text-sm text-muted">{t('bonuses.sim_intro')}</p>
        <Segmented
          label={t('bonuses.scope')}
          value={scope}
          onChange={setScope}
          options={[
            { value: 'all', label: t('bonuses.sim_any_product') },
            { value: 'product', label: t('bonuses.scope_product') },
          ]}
        />
        {scope === 'product' && (
          <ProductCombobox label={t('bonuses.product')} selected={product} onSelect={setProduct} />
        )}
        <Input
          label={t('bonuses.sim_quantity')}
          inputMode="decimal"
          value={text}
          onChange={(event) => setText(event.target.value)}
          error={text.trim() && quantity === null ? t('bonuses.v_quantity') : undefined}
        />
      </div>

      <div className="flex flex-col gap-3 rounded-2xl border border-line bg-subtle/50 p-5">
        <div className="flex items-center justify-between">
          <span className="text-xs font-medium tracking-wide text-muted uppercase">
            {t('bonuses.sim_result')}
          </span>
          {simulation.isFetching && <Spinner className="scale-75" />}
        </div>
        {simulation.isError ? (
          <Alert tone="error">{t('common.load_error')}</Alert>
        ) : !result ? (
          <p className="text-sm text-faint">{t('bonuses.sim_prompt')}</p>
        ) : (
          <>
            <p className="text-3xl font-semibold tabular-nums" data-testid="sim-total">
              +{formatQuantity(result.total_bonus, unit)}
            </p>
            {result.breakdown.length === 0 ? (
              <p className="text-sm text-muted">{t('bonuses.sim_none')}</p>
            ) : (
              <ul className="flex flex-col gap-1.5 text-sm">
                {result.breakdown.map((row) => (
                  <li key={row.rule_id} className="flex justify-between gap-3 tabular-nums">
                    <span className="text-muted">
                      {t('bonuses.sim_row', { buy: formatQuantity(row.buy_qty, unit), times: row.times })}
                    </span>
                    <span className="font-medium">+{formatQuantity(row.bonus_qty, unit)}</span>
                  </li>
                ))}
              </ul>
            )}
          </>
        )}
      </div>
    </div>
  )
}

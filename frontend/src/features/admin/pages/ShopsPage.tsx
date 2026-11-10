import { useEffect, useState } from 'react'
import { useTranslation } from 'react-i18next'
import { useSearchParams } from 'react-router'

import { toApiError } from '@/shared/api/errors'
import { useDebounce } from '@/shared/hooks/useDebounce'
import { errorMessage } from '@/shared/i18n'
import { Alert } from '@/shared/ui/Alert'
import { Button } from '@/shared/ui/Button'
import { ConfirmDialog } from '@/shared/ui/ConfirmDialog'
import { EmptyState } from '@/shared/ui/EmptyState'
import { Input } from '@/shared/ui/Input'
import { Pagination } from '@/shared/ui/Pagination'
import { Select } from '@/shared/ui/Select'

import { CreateShopModal, EditShopModal } from '../components/ShopFormModal'
import { ResetPasswordModal } from '../components/ResetPasswordModal'
import { ShopsTable, type ShopAction } from '../components/ShopsTable'
import { SubscriptionModal } from '../components/SubscriptionModal'
import { useShops, useToggleShopActive } from '../hooks'
import {
  REGIONS,
  type Region,
  type Shop,
  type ShopListParams,
  type ShopOrdering,
  type SubscriptionStatus,
} from '../types'

const PAGE_SIZE = 25
const ORDERINGS: readonly ShopOrdering[] = [
  'name',
  '-name',
  'created_at',
  '-created_at',
  'plan_expires_at',
  '-plan_expires_at',
  'region',
  '-region',
]
const SUBSCRIPTIONS: readonly SubscriptionStatus[] = ['active', 'expiring', 'expired', 'unlimited']

function pick<T extends string>(value: string | null, allowed: readonly T[]): T | undefined {
  return allowed.find((item) => item === value)
}

export default function ShopsPage() {
  const { t } = useTranslation()
  const [searchParams, setSearchParams] = useSearchParams()
  const [searchText, setSearchText] = useState(searchParams.get('search') ?? '')
  const search = useDebounce(searchText.trim(), 300)

  const page = Math.max(1, Number(searchParams.get('page')) || 1)
  const ordering = pick(searchParams.get('ordering'), ORDERINGS) ?? '-created_at'
  const params: ShopListParams = {
    page,
    page_size: PAGE_SIZE,
    search: search || undefined,
    is_active: pick(searchParams.get('is_active'), ['true', 'false'] as const),
    region: pick(searchParams.get('region'), REGIONS),
    subscription: pick(searchParams.get('subscription'), SUBSCRIPTIONS),
    ordering,
  }
  const shops = useShops(params)

  function updateParams(patch: Record<string, string | undefined>, resetPage = true) {
    setSearchParams(
      (prev) => {
        const next = new URLSearchParams(prev)
        for (const [key, value] of Object.entries(patch)) {
          if (value) next.set(key, value)
          else next.delete(key)
        }
        if (resetPage) next.delete('page')
        return next
      },
      { replace: true },
    )
  }

  // Keep the debounced search term in the URL (shareable, survives reload).
  useEffect(() => {
    setSearchParams(
      (prev) => {
        if ((prev.get('search') ?? '') === search) return prev
        const next = new URLSearchParams(prev)
        if (search) next.set('search', search)
        else next.delete('search')
        next.delete('page')
        return next
      },
      { replace: true },
    )
  }, [search, setSearchParams])

  const [createOpen, setCreateOpen] = useState(false)
  const [editShop, setEditShop] = useState<Shop | null>(null)
  const [resetShop, setResetShop] = useState<Shop | null>(null)
  const [subscriptionShop, setSubscriptionShop] = useState<Shop | null>(null)
  const [toggleShop, setToggleShop] = useState<Shop | null>(null)
  const [toggleError, setToggleError] = useState<string | null>(null)
  const toggle = useToggleShopActive()

  function onAction(action: ShopAction, shop: Shop) {
    if (action === 'edit') setEditShop(shop)
    else if (action === 'reset') setResetShop(shop)
    else if (action === 'subscription') setSubscriptionShop(shop)
    else {
      setToggleError(null)
      setToggleShop(shop)
    }
  }

  async function confirmToggle() {
    if (!toggleShop) return
    try {
      await toggle.mutateAsync(toggleShop.id)
      setToggleShop(null)
    } catch (error) {
      const apiError = toApiError(error)
      setToggleError(errorMessage(apiError.code, apiError.message))
    }
  }

  const regionOptions = REGIONS.map((code) => ({ value: code, label: t(`regions.${code}`) }))
  const hasFilters = Boolean(search || params.is_active || params.region || params.subscription)

  return (
    <div className="flex flex-col gap-6">
      <header className="flex flex-wrap items-end justify-between gap-4">
        <div>
          <h1 className="text-2xl font-semibold tracking-tight sm:text-3xl">{t('shops.title')}</h1>
          <p className="text-sm text-muted">{t('shops.subtitle')}</p>
        </div>
        <Button onClick={() => setCreateOpen(true)}>+ {t('shops.create')}</Button>
      </header>

      <section className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
        <Input
          label={t('common.search')}
          type="search"
          placeholder={t('shops.search_placeholder')}
          value={searchText}
          onChange={(event) => setSearchText(event.target.value)}
        />
        <Select
          label={t('shops.filter_status')}
          placeholder={t('common.all')}
          options={[
            { value: 'true', label: t('shops.status_active') },
            { value: 'false', label: t('shops.status_blocked') },
          ]}
          value={params.is_active ?? ''}
          onChange={(event) => updateParams({ is_active: event.target.value || undefined })}
        />
        <Select
          label={t('shops.filter_subscription')}
          placeholder={t('common.all')}
          options={SUBSCRIPTIONS.map((value) => ({ value, label: t(`shops.sub_${value}`) }))}
          value={params.subscription ?? ''}
          onChange={(event) => updateParams({ subscription: event.target.value || undefined })}
        />
        <Select
          label={t('shops.filter_region')}
          placeholder={t('common.all')}
          options={regionOptions}
          value={params.region ?? ''}
          onChange={(event) => updateParams({ region: (event.target.value as Region) || undefined })}
        />
      </section>

      <section className="card">
        {shops.isError ? (
          <div className="flex flex-col items-start gap-3 p-4">
            <Alert tone="error">{t('common.load_error')}</Alert>
            <Button variant="secondary" size="sm" onClick={() => void shops.refetch()}>
              {t('common.retry')}
            </Button>
          </div>
        ) : !shops.isPending && shops.data.count === 0 ? (
          <EmptyState
            title={t('shops.empty_title')}
            text={hasFilters ? t('shops.empty_text') : undefined}
            action={!hasFilters && <Button onClick={() => setCreateOpen(true)}>+ {t('shops.create')}</Button>}
          />
        ) : (
          <>
            <ShopsTable
              shops={shops.data?.results ?? []}
              loading={shops.isPending}
              ordering={ordering}
              onSort={(value) => updateParams({ ordering: value })}
              onAction={onAction}
            />
            {shops.data && (
              <div className="border-t border-line px-3 ">
                <Pagination
                  page={page}
                  pageSize={PAGE_SIZE}
                  count={shops.data.count}
                  onPageChange={(next) => updateParams({ page: String(next) }, false)}
                />
              </div>
            )}
          </>
        )}
      </section>

      <CreateShopModal open={createOpen} onClose={() => setCreateOpen(false)} />
      <EditShopModal shop={editShop} onClose={() => setEditShop(null)} />
      <ResetPasswordModal shop={resetShop} onClose={() => setResetShop(null)} />
      <SubscriptionModal shop={subscriptionShop} onClose={() => setSubscriptionShop(null)} />
      <ConfirmDialog
        open={toggleShop !== null}
        title={toggleShop?.is_active ? t('shops.block_title') : t('shops.unblock_title')}
        tone={toggleShop?.is_active ? 'danger' : 'primary'}
        confirmLabel={toggleShop?.is_active ? t('shops.block') : t('shops.unblock')}
        pending={toggle.isPending}
        onConfirm={() => void confirmToggle()}
        onClose={() => setToggleShop(null)}
      >
        {toggleError && (
          <div className="mb-3">
            <Alert tone="error">{toggleError}</Alert>
          </div>
        )}
        {toggleShop &&
          (toggleShop.is_active
            ? t('shops.block_text', { name: toggleShop.name })
            : t('shops.unblock_text', { name: toggleShop.name }))}
      </ConfirmDialog>
    </div>
  )
}

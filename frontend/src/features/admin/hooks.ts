import {
  keepPreviousData,
  useInfiniteQuery,
  useMutation,
  useQuery,
  useQueryClient,
} from '@tanstack/react-query'

import { cursorFrom } from '@/features/products/api'

import type { Uuid } from '@/shared/api/types'

import {
  createShop,
  extendSubscription,
  getMySubscription,
  getOverview,
  listAuditLogs,
  getPricing,
  giftDays,
  updatePricing,
  listShops,
  resetShopPassword,
  toggleShopActive,
  updateShop,
} from './api'
import type { AuditParams, ExtendSubscriptionInput, ShopFields, ShopListParams } from './types'

export const adminKeys = {
  all: ['admin'] as const,
  shops: () => [...adminKeys.all, 'shops'] as const,
  shopList: (params: ShopListParams) => [...adminKeys.shops(), 'list', params] as const,
}

export function useShops(params: ShopListParams) {
  return useQuery({
    queryKey: adminKeys.shopList(params),
    queryFn: () => listShops(params),
    placeholderData: keepPreviousData,
  })
}

/** Lightweight count query (page_size=1) for KPI cards. */
export function useShopCount(filters: Omit<ShopListParams, 'page' | 'page_size'>) {
  const params: ShopListParams = { page: 1, page_size: 1, ...filters }
  return useQuery({
    queryKey: adminKeys.shopList(params),
    queryFn: () => listShops(params),
    select: (data) => data.count,
  })
}

function useInvalidateShops() {
  const queryClient = useQueryClient()
  return () => queryClient.invalidateQueries({ queryKey: adminKeys.shops() })
}

export function useCreateShop() {
  const invalidate = useInvalidateShops()
  return useMutation({ mutationFn: createShop, onSuccess: invalidate })
}

export function useUpdateShop() {
  const invalidate = useInvalidateShops()
  return useMutation({
    mutationFn: ({ id, input }: { id: Uuid; input: ShopFields }) => updateShop(id, input),
    onSuccess: invalidate,
  })
}

export function useResetShopPassword() {
  const invalidate = useInvalidateShops()
  return useMutation({ mutationFn: resetShopPassword, onSuccess: invalidate })
}

export function useToggleShopActive() {
  const invalidate = useInvalidateShops()
  return useMutation({ mutationFn: toggleShopActive, onSuccess: invalidate })
}

export function useExtendSubscription() {
  const invalidate = useInvalidateShops()
  return useMutation({
    mutationFn: ({ id, input }: { id: Uuid; input: ExtendSubscriptionInput }) =>
      extendSubscription(id, input),
    onSuccess: invalidate,
  })
}

export const pricingKeys = { pricing: ['pricing'] as const, mine: ['my-subscription'] as const }

export function usePricing(enabled = true) {
  return useQuery({ queryKey: pricingKeys.pricing, queryFn: getPricing, enabled })
}

export function useUpdatePricing() {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: updatePricing,
    onSuccess: (data) => queryClient.setQueryData(pricingKeys.pricing, data),
  })
}

export function useGiftDays() {
  const invalidate = useInvalidateShops()
  return useMutation({
    mutationFn: ({ id, input }: { id: Uuid; input: { days: number; note?: string } }) => giftDays(id, input),
    onSuccess: invalidate,
  })
}

export function useMySubscription() {
  return useQuery({ queryKey: pricingKeys.mine, queryFn: getMySubscription })
}

export function useOverview() {
  return useQuery({ queryKey: ['admin', 'overview'], queryFn: getOverview, staleTime: 60_000 })
}

export function useAuditLogs(params: AuditParams) {
  return useInfiniteQuery({
    queryKey: ['admin', 'audit', params],
    queryFn: ({ pageParam }) => listAuditLogs(params, pageParam),
    initialPageParam: null as string | null,
    getNextPageParam: (page) => cursorFrom(page.next),
  })
}

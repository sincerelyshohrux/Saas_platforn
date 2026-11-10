import {
  keepPreviousData,
  useInfiniteQuery,
  useMutation,
  useQuery,
  useQueryClient,
} from '@tanstack/react-query'
import { useEffect } from 'react'

import type { Uuid } from '@/shared/api/types'

import {
  adjustStock,
  bulkSetCategory,
  createCategory,
  deleteCategory,
  listCategories,
  renameCategory,
  createProduct,
  cursorFrom,
  deactivateProduct,
  deleteProductImage,
  getCatalogStats,
  getImportJob,
  listMovements,
  listProducts,
  searchProducts,
  updateProduct,
  uploadProductImage,
  addStock,
} from './api'
import type { ProductInput, ProductListParams, StockMovementParams } from './types'

export const productKeys = {
  all: ['products'] as const,
  lists: () => [...productKeys.all, 'list'] as const,
  list: (params: ProductListParams) => [...productKeys.lists(), params] as const,
  search: (q: string) => [...productKeys.all, 'search', q] as const,
  stats: () => [...productKeys.all, 'stats'] as const,
  importJob: (id: Uuid) => [...productKeys.all, 'import', id] as const,
  movements: (params: StockMovementParams) => ['stock', 'movements', params] as const,
  categories: ['categories'] as const,
}

/** Anything that changes products or stock invalidates lists, search, stats and the ledger. */
function useInvalidateCatalog() {
  const queryClient = useQueryClient()
  return () =>
    Promise.all([
      queryClient.invalidateQueries({ queryKey: productKeys.all }),
      queryClient.invalidateQueries({ queryKey: ['stock'] }),
      queryClient.invalidateQueries({ queryKey: productKeys.categories }),
    ])
}

export function useCategories(enabled = true) {
  return useQuery({ queryKey: productKeys.categories, queryFn: listCategories, enabled, staleTime: 30_000 })
}

export function useSaveCategory() {
  const invalidate = useInvalidateCatalog()
  return useMutation({
    mutationFn: ({ id, name }: { id: Uuid | null; name: string }) =>
      id ? renameCategory(id, name) : createCategory(name),
    onSuccess: invalidate,
  })
}

export function useDeleteCategory() {
  const invalidate = useInvalidateCatalog()
  return useMutation({ mutationFn: deleteCategory, onSuccess: invalidate })
}

export function useBulkSetCategory() {
  const invalidate = useInvalidateCatalog()
  return useMutation({
    mutationFn: ({ ids, categoryId }: { ids: Uuid[]; categoryId: Uuid | null }) =>
      bulkSetCategory(ids, categoryId),
    onSuccess: invalidate,
  })
}

export function useProducts(params: ProductListParams) {
  return useQuery({
    queryKey: productKeys.list(params),
    queryFn: () => listProducts(params),
    placeholderData: keepPreviousData,
  })
}

export function useCatalogStats(enabled = true) {
  return useQuery({ queryKey: productKeys.stats(), queryFn: getCatalogStats, enabled })
}

/** Results are keyed by the exact (debounced) term: stale results of a previous term are never shown. */
export function useProductSearch(term: string) {
  return useQuery({
    queryKey: productKeys.search(term),
    queryFn: () => searchProducts(term),
    enabled: term.length > 0,
    staleTime: 10_000,
  })
}

export function useCreateProduct() {
  const invalidate = useInvalidateCatalog()
  return useMutation({ mutationFn: (input: ProductInput) => createProduct(input), onSuccess: invalidate })
}

export function useUpdateProduct() {
  const invalidate = useInvalidateCatalog()
  return useMutation({
    mutationFn: ({ id, input }: { id: Uuid; input: Partial<ProductInput> }) => updateProduct(id, input),
    onSuccess: invalidate,
  })
}

export function useDeactivateProduct() {
  const invalidate = useInvalidateCatalog()
  return useMutation({ mutationFn: deactivateProduct, onSuccess: invalidate })
}

export function useProductImage() {
  const invalidate = useInvalidateCatalog()
  return useMutation({
    mutationFn: ({ id, file }: { id: Uuid; file: File | null }) =>
      file ? uploadProductImage(id, file) : deleteProductImage(id),
    onSuccess: invalidate,
  })
}

export function useAddStock() {
  const invalidate = useInvalidateCatalog()
  return useMutation({
    mutationFn: ({ input, key }: { input: Parameters<typeof addStock>[0]; key: string }) =>
      addStock(input, key),
    onSuccess: invalidate,
  })
}

export function useAdjustStock() {
  const invalidate = useInvalidateCatalog()
  return useMutation({
    mutationFn: ({ input, key }: { input: Parameters<typeof adjustStock>[0]; key: string }) =>
      adjustStock(input, key),
    onSuccess: invalidate,
  })
}

/** Polls every 2 s until the job is done or failed. */
export function useImportJob(id: Uuid | null) {
  const queryClient = useQueryClient()
  const query = useQuery({
    queryKey: productKeys.importJob(id ?? 'none'),
    queryFn: () => getImportJob(id as Uuid),
    enabled: id !== null,
    refetchInterval: (q) => {
      const status = q.state.data?.status
      return status === 'done' || status === 'failed' ? false : 2000
    },
  })
  const done = query.data?.status === 'done'
  useEffect(() => {
    // Refresh catalog views once the import finishes. The job query itself is NOT invalidated:
    // invalidating a query from inside its own fetch cancels that fetch and the dialog never updates.
    if (!done) return
    void queryClient.invalidateQueries({ queryKey: productKeys.lists() })
    void queryClient.invalidateQueries({ queryKey: productKeys.stats() })
    void queryClient.invalidateQueries({ queryKey: [...productKeys.all, 'search'] })
    void queryClient.invalidateQueries({ queryKey: productKeys.categories })
  }, [done, queryClient])
  return query
}

export function useStockMovements(params: StockMovementParams) {
  return useInfiniteQuery({
    queryKey: productKeys.movements(params),
    queryFn: ({ pageParam }) => listMovements(params, pageParam),
    initialPageParam: null as string | null,
    getNextPageParam: (page) => cursorFrom(page.next),
  })
}

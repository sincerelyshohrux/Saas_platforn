import { cleanParams } from '@/features/admin/api'
import { api } from '@/shared/api/client'
import type { CursorPage, Paginated, Uuid } from '@/shared/api/types'

import type {
  CatalogStats,
  Category,
  ImportJob,
  Product,
  ProductInput,
  ProductListParams,
  ProductSearchResult,
  StockMovement,
  StockMovementParams,
  StockResult,
} from './types'

export async function listProducts(params: ProductListParams): Promise<Paginated<Product>> {
  const { data } = await api.get<Paginated<Product>>('/products/', { params: cleanParams(params) })
  return data
}

export async function listCategories(): Promise<Category[]> {
  const { data } = await api.get<Category[]>('/categories/')
  return data
}

export async function createCategory(name: string): Promise<Category> {
  const { data } = await api.post<Category>('/categories/', { name })
  return data
}

export async function renameCategory(id: Uuid, name: string): Promise<Category> {
  const { data } = await api.patch<Category>(`/categories/${id}/`, { name })
  return data
}

export async function deleteCategory(id: Uuid): Promise<void> {
  await api.delete(`/categories/${id}/`)
}

export async function bulkSetCategory(productIds: Uuid[], categoryId: Uuid | null): Promise<number> {
  const { data } = await api.post<{ updated: number }>('/products/bulk-category/', {
    product_ids: productIds,
    category_id: categoryId,
  })
  return data.updated
}

export async function searchProducts(q: string): Promise<ProductSearchResult[]> {
  const { data } = await api.get<ProductSearchResult[]>('/products/search/', { params: { q } })
  return data
}

export async function getCatalogStats(): Promise<CatalogStats> {
  const { data } = await api.get<CatalogStats>('/products/stats/')
  return data
}

export async function createProduct(input: ProductInput): Promise<Product> {
  const { data } = await api.post<Product>('/products/', input)
  return data
}

export async function updateProduct(id: Uuid, input: Partial<ProductInput>): Promise<Product> {
  const { data } = await api.patch<Product>(`/products/${id}/`, input)
  return data
}

export async function deactivateProduct(id: Uuid): Promise<void> {
  await api.delete(`/products/${id}/`)
}

export async function uploadProductImage(id: Uuid, file: File): Promise<Product> {
  const form = new FormData()
  form.append('image', file)
  const { data } = await api.post<Product>(`/products/${id}/image/`, form)
  return data
}

export async function deleteProductImage(id: Uuid): Promise<Product> {
  const { data } = await api.delete<Product>(`/products/${id}/image/`)
  return data
}

export async function startImport(file: File, onProgress?: (percent: number) => void): Promise<Uuid> {
  const form = new FormData()
  form.append('file', file)
  const { data } = await api.post<{ job_id: Uuid }>('/products/import/', form, {
    onUploadProgress: (event) => {
      if (event.total) onProgress?.(Math.round((event.loaded / event.total) * 100))
    },
  })
  return data.job_id
}

export async function getImportJob(id: Uuid): Promise<ImportJob> {
  const { data } = await api.get<ImportJob>(`/products/import/${id}/`)
  return data
}

/** `errors_url` is relative to the API base; downloaded as an authenticated blob. */
export async function downloadImportErrors(errorsUrl: string): Promise<Blob> {
  const { data } = await api.get<Blob>(errorsUrl, { responseType: 'blob' })
  return data
}

export async function addStock(
  input: { product_id: Uuid; quantity: string; note?: string },
  idempotencyKey: string,
): Promise<StockResult> {
  const { data } = await api.post<StockResult>('/stock/add/', input, {
    headers: { 'Idempotency-Key': idempotencyKey },
  })
  return data
}

export async function adjustStock(
  input: { product_id: Uuid; quantity: string; reason: string },
  idempotencyKey: string,
): Promise<StockResult> {
  const { data } = await api.post<StockResult>('/stock/adjust/', input, {
    headers: { 'Idempotency-Key': idempotencyKey },
  })
  return data
}

export async function listMovements(
  params: StockMovementParams,
  cursor: string | null,
): Promise<CursorPage<StockMovement>> {
  const { data } = await api.get<CursorPage<StockMovement>>('/stock/movements/', {
    params: cleanParams({ ...params, cursor: cursor ?? undefined }),
  })
  return data
}

/** DRF returns an absolute `next` URL; we only need its `cursor` parameter. */
export function cursorFrom(url: string | null): string | null {
  if (!url) return null
  return new URL(url, window.location.origin).searchParams.get('cursor')
}

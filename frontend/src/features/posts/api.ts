import { api } from '@/shared/api/client'
import type { Paginated, Uuid } from '@/shared/api/types'

import type { InstagramStatus, PostUpdate, ScheduledPost } from './types'

export const postKeys = {
  all: ['instagram-posts'] as const,
  list: (page: number) => [...postKeys.all, 'list', page] as const,
  status: () => [...postKeys.all, 'status'] as const,
}

export async function listPosts(page: number): Promise<Paginated<ScheduledPost>> {
  const { data } = await api.get<Paginated<ScheduledPost>>('/admin/instagram/posts/', { params: { page } })
  return data
}

export async function getInstagramStatus(): Promise<InstagramStatus> {
  const { data } = await api.get<InstagramStatus>('/admin/instagram/status/')
  return data
}

export async function createPost(form: FormData): Promise<ScheduledPost> {
  // Large video: no client timeout for this one request.
  const { data } = await api.post<ScheduledPost>('/admin/instagram/posts/', form, { timeout: 0 })
  return data
}

export async function updatePost(id: Uuid, input: PostUpdate): Promise<ScheduledPost> {
  const { data } = await api.patch<ScheduledPost>(`/admin/instagram/posts/${id}/`, input)
  return data
}

export async function approvePost(id: Uuid): Promise<ScheduledPost> {
  const { data } = await api.post<ScheduledPost>(`/admin/instagram/posts/${id}/approve/`)
  return data
}

export async function cancelPost(id: Uuid): Promise<ScheduledPost> {
  const { data } = await api.post<ScheduledPost>(`/admin/instagram/posts/${id}/cancel/`)
  return data
}

export async function deletePost(id: Uuid): Promise<void> {
  await api.delete(`/admin/instagram/posts/${id}/`)
}

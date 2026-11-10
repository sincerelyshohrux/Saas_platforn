import { api } from '@/shared/api/client'

import type { AuthUser, LoginResponse } from './types'

export async function login(username: string, password: string): Promise<LoginResponse> {
  const { data } = await api.post<LoginResponse>('/auth/login/', { username, password })
  return data
}

export async function logout(): Promise<void> {
  await api.post('/auth/logout/')
}

export async function fetchMe(): Promise<AuthUser> {
  const { data } = await api.get<AuthUser>('/auth/me/')
  return data
}

export async function changePassword(oldPassword: string, newPassword: string): Promise<string> {
  const { data } = await api.post<{ access: string }>('/auth/change-password/', {
    old_password: oldPassword,
    new_password: newPassword,
  })
  return data.access
}

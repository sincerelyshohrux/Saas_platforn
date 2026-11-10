import { isAxiosError } from 'axios'
import type { FieldValues, Path, UseFormSetError } from 'react-hook-form'

import type { ApiErrorBody } from './types'

export class ApiError extends Error {
  readonly status: number
  readonly code: string
  readonly fields: Record<string, string[]>

  constructor(status: number, body: ApiErrorBody) {
    super(body.detail)
    this.name = 'ApiError'
    this.status = status
    this.code = body.code
    this.fields = body.fields ?? {}
  }
}

function isErrorBody(value: unknown): value is ApiErrorBody {
  return (
    typeof value === 'object' &&
    value !== null &&
    typeof (value as { code?: unknown }).code === 'string' &&
    typeof (value as { detail?: unknown }).detail === 'string'
  )
}

/** Normalize anything thrown by axios/fetch into an ApiError. */
export function toApiError(error: unknown): ApiError {
  if (error instanceof ApiError) return error
  if (isAxiosError(error)) {
    if (!error.response) return new ApiError(0, { code: 'network_error', detail: error.message })
    const data: unknown = error.response.data
    if (isErrorBody(data)) return new ApiError(error.response.status, data)
    return new ApiError(error.response.status, { code: 'unknown_error', detail: error.message })
  }
  return new ApiError(0, {
    code: 'unknown_error',
    detail: error instanceof Error ? error.message : String(error),
  })
}

/**
 * Map backend `fields` errors onto react-hook-form inputs. Returns messages that matched no input
 * (show them in a form-level alert). `fieldMap` renames backend fields → form fields.
 */
export function applyFieldErrors<T extends FieldValues>(
  error: ApiError,
  setError: UseFormSetError<T>,
  knownFields: readonly Path<T>[],
  fieldMap: Partial<Record<string, Path<T>>> = {},
): string[] {
  const unmatched: string[] = []
  for (const [field, messages] of Object.entries(error.fields)) {
    const target = fieldMap[field] ?? (field as Path<T>)
    if (knownFields.includes(target)) {
      setError(target, { type: 'server', message: messages.join(' ') })
    } else {
      unmatched.push(...messages)
    }
  }
  return unmatched
}

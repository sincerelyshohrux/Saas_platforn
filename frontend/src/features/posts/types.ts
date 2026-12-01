import type { IsoDateTime, Uuid } from '@/shared/api/types'

export const POST_STATUSES = ['draft', 'approved', 'publishing', 'published', 'failed', 'cancelled'] as const
export type PostStatus = (typeof POST_STATUSES)[number]

export interface ScheduledPost {
  id: Uuid
  title: string
  caption: string
  ai_generated: boolean
  publish_at: IsoDateTime
  status: PostStatus
  video_size: number
  /** Signed, time-limited link (also what Instagram downloads). */
  video_url: string
  cover_url: string
  permalink: string
  error: string
  approved_at: IsoDateTime | null
  approved_by_name: string
  published_at: IsoDateTime | null
  created_at: IsoDateTime
  updated_at: IsoDateTime
}

export interface InstagramStatus {
  configured: boolean
  account_id: string
  token_expires_at: IsoDateTime | null
  video_max_bytes: number
}

export interface PostUpdate {
  title?: string
  caption?: string
  ai_generated?: boolean
  publish_at?: IsoDateTime
}

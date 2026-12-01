import dayjs from 'dayjs'
import { z } from 'zod'

import i18n from '@/shared/i18n'
import { APP_TZ } from '@/shared/utils/date'

import type { PostStatus } from './types'

export const CAPTION_MAX = 2200
export const HASHTAG_MAX = 30
/** The server refuses a time closer than 5 minutes; the form asks for a little more. */
export const MIN_LEAD_MINUTES = 10
const LOCAL_FORMAT = 'YYYY-MM-DDTHH:mm'

export function hashtagCount(caption: string): number {
  return (caption.match(/#/g) ?? []).length
}

/** `<input type="datetime-local">` value, read as Tashkent time → ISO UTC. Empty or broken → null. */
export function fromLocalInput(value: string): string | null {
  if (!/^\d{4}-\d{2}-\d{2}T\d{2}:\d{2}$/.test(value)) return null
  return dayjs.tz(value, LOCAL_FORMAT, APP_TZ).toISOString()
}

export function toLocalInput(iso: string): string {
  return dayjs(iso).tz(APP_TZ).format(LOCAL_FORMAT)
}

/** Default slot: tomorrow 19:00 Tashkent (evening is when the audience scrolls). */
export function defaultPublishAt(now: Date = new Date()): string {
  return dayjs(now).tz(APP_TZ).add(1, 'day').hour(19).minute(0).format(LOCAL_FORMAT)
}

export function postSchema(maxBytes: number, now: () => Date = () => new Date()) {
  return z.object({
    title: z.string().trim().min(1, i18n.t('posts.v_title')).max(120),
    caption: z
      .string()
      .trim()
      .min(1, i18n.t('posts.v_caption'))
      .max(CAPTION_MAX, i18n.t('posts.v_caption_long', { max: CAPTION_MAX }))
      .refine(
        (value) => hashtagCount(value) <= HASHTAG_MAX,
        i18n.t('posts.v_hashtags', { max: HASHTAG_MAX }),
      ),
    ai_generated: z.boolean(),
    publish_at: z.string().refine(
      (value) => {
        const iso = fromLocalInput(value)
        return iso !== null && dayjs(iso).diff(now(), 'minute', true) >= MIN_LEAD_MINUTES
      },
      i18n.t('posts.v_time', { minutes: MIN_LEAD_MINUTES }),
    ),
    video: z
      .instanceof(File, { message: i18n.t('posts.v_video') })
      .refine((file) => /\.(mp4|mov)$/i.test(file.name), i18n.t('posts.v_video'))
      .refine(
        (file) => file.size <= maxBytes,
        i18n.t('posts.v_video_big', { mb: Math.floor(maxBytes / 1048576) }),
      ),
    cover: z
      .instanceof(File)
      .refine((file) => /\.(jpe?g|png)$/i.test(file.name), i18n.t('posts.v_cover'))
      .nullable(),
  })
}

export type PostForm = z.output<ReturnType<typeof postSchema>>

export function toFormData(form: PostForm): FormData {
  const data = new FormData()
  data.append('title', form.title)
  data.append('caption', form.caption)
  data.append('ai_generated', String(form.ai_generated))
  data.append('publish_at', fromLocalInput(form.publish_at) ?? '')
  data.append('video', form.video)
  if (form.cover) data.append('cover', form.cover)
  return data
}

export interface FactoryMeta {
  title: string
  caption: string
  ai_generated: boolean
}

/** The content factory's post.json (marketing/factory) → form fields. Anything else → null. */
export function parsePostJson(text: string): FactoryMeta | null {
  let data: unknown
  try {
    data = JSON.parse(text)
  } catch {
    return null
  }
  if (typeof data !== 'object' || data === null) return null
  const record = data as Record<string, unknown>
  if (typeof record.caption !== 'string' || typeof record.title !== 'string') return null
  return {
    title: record.title.slice(0, 120),
    caption: record.caption,
    // The factory marks AI-voiced videos; when the flag is missing, keep the label on (the safe side).
    ai_generated: record.ai_generated !== false,
  }
}

export const STATUS_TONE: Record<PostStatus, 'neutral' | 'info' | 'warning' | 'success' | 'danger'> = {
  draft: 'neutral',
  approved: 'info',
  publishing: 'warning',
  published: 'success',
  failed: 'danger',
  cancelled: 'neutral',
}

export const canEdit = (status: PostStatus) => status === 'draft'
export const canApprove = (status: PostStatus) => status === 'draft'
export const canCancel = (status: PostStatus) => status === 'draft' || status === 'approved'
export const canDelete = (status: PostStatus) => ['draft', 'cancelled', 'failed'].includes(status)

export function formatBytes(bytes: number): string {
  if (bytes < 1024 * 1024) return `${Math.max(1, Math.round(bytes / 1024))} KB`
  return `${(bytes / 1048576).toFixed(1)} MB`
}

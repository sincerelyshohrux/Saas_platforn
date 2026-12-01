import { keepPreviousData, useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useState, type ReactNode } from 'react'
import { useTranslation } from 'react-i18next'

import { toApiError } from '@/shared/api/errors'
import { errorMessage } from '@/shared/i18n'
import { Alert } from '@/shared/ui/Alert'
import { Badge } from '@/shared/ui/Badge'
import { Button } from '@/shared/ui/Button'
import { cn } from '@/shared/ui/cn'
import { ConfirmDialog } from '@/shared/ui/ConfirmDialog'
import { EmptyState } from '@/shared/ui/EmptyState'
import { IconPlus, IconUpload } from '@/shared/ui/icons'
import { fieldClass, Input } from '@/shared/ui/Input'
import { Modal } from '@/shared/ui/Modal'
import { PageHeader } from '@/shared/ui/PageHeader'
import { Pagination } from '@/shared/ui/Pagination'
import { Skeleton } from '@/shared/ui/Skeleton'
import { Switch } from '@/shared/ui/Switch'
import { formatDateTime } from '@/shared/utils/date'

import {
  approvePost,
  cancelPost,
  createPost,
  deletePost,
  getInstagramStatus,
  listPosts,
  postKeys,
  updatePost,
} from '../api'
import {
  CAPTION_MAX,
  canApprove,
  canCancel,
  canDelete,
  canEdit,
  defaultPublishAt,
  formatBytes,
  fromLocalInput,
  hashtagCount,
  HASHTAG_MAX,
  parsePostJson,
  postSchema,
  STATUS_TONE,
  toFormData,
  toLocalInput,
} from '../postSchema'
import type { ScheduledPost } from '../types'

const PAGE_SIZE = 25
const FALLBACK_MAX_BYTES = 100 * 1024 * 1024

function apiErrorText(err: unknown): string {
  const apiError = toApiError(err)
  return Object.values(apiError.fields).flat()[0] ?? errorMessage(apiError.code, apiError.message)
}

/** Owner: Reels for @karvon_tech. Nothing goes out until the owner approves the post explicitly. */
export default function PostsPage() {
  const { t } = useTranslation()
  const [page, setPage] = useState(1)
  const [creating, setCreating] = useState(false)
  const [selected, setSelected] = useState<ScheduledPost | null>(null)

  const status = useQuery({ queryKey: postKeys.status(), queryFn: getInstagramStatus })
  const query = useQuery({
    queryKey: postKeys.list(page),
    queryFn: () => listPosts(page),
    placeholderData: keepPreviousData,
    refetchInterval: 60_000,
  })

  return (
    <div className="flex flex-col gap-6">
      <PageHeader
        title={t('posts.title')}
        subtitle={t('posts.subtitle')}
        actions={
          <Button onClick={() => setCreating(true)}>
            <IconPlus size={16} />
            {t('posts.new')}
          </Button>
        }
      />
      {status.data && !status.data.configured && <Alert tone="warning">{t('posts.not_connected')}</Alert>}
      <section className="card overflow-hidden">
        {query.isError ? (
          <div className="p-5">
            <Alert tone="error">{t('common.load_error')}</Alert>
          </div>
        ) : !query.data ? (
          <div className="p-5">
            <Skeleton className="h-40" />
          </div>
        ) : query.data.results.length === 0 ? (
          <EmptyState icon={<IconUpload />} title={t('posts.empty')} text={t('posts.empty_text')} />
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full min-w-[720px] text-left text-sm" data-testid="posts-table">
              <thead className="table-head">
                <tr>
                  <th className="px-4 py-3">{t('posts.col_post')}</th>
                  <th className="px-4 py-3">{t('posts.col_time')}</th>
                  <th className="px-4 py-3">{t('posts.col_status')}</th>
                  <th className="px-4 py-3" />
                </tr>
              </thead>
              <tbody className="divide-y divide-line">
                {query.data.results.map((post) => (
                  <tr key={post.id}>
                    <td className="px-4 py-2">
                      <div className="flex items-center gap-3">
                        {post.cover_url ? (
                          <img src={post.cover_url} alt="" className="h-14 w-8 rounded-md object-cover" />
                        ) : (
                          <div className="h-14 w-8 rounded-md bg-subtle" />
                        )}
                        <div>
                          <p className="font-medium">{post.title}</p>
                          <p className="text-xs text-faint">
                            {formatBytes(post.video_size)}
                            {post.ai_generated && ` · ${t('posts.ai_badge')}`}
                          </p>
                        </div>
                      </div>
                    </td>
                    <td className="px-4 py-2 whitespace-nowrap">{formatDateTime(post.publish_at)}</td>
                    <td className="px-4 py-2">
                      <Badge tone={STATUS_TONE[post.status]} dot>
                        {t(`posts.status_${post.status}`)}
                      </Badge>
                    </td>
                    <td className="px-4 py-2 text-right">
                      <Button size="sm" variant="secondary" onClick={() => setSelected(post)}>
                        {t('posts.open')}
                      </Button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
        {query.data && query.data.count > PAGE_SIZE && (
          <div className="px-4">
            <Pagination page={page} pageSize={PAGE_SIZE} count={query.data.count} onPageChange={setPage} />
          </div>
        )}
      </section>
      {creating && (
        <NewPostModal
          maxBytes={status.data?.video_max_bytes ?? FALLBACK_MAX_BYTES}
          onClose={() => setCreating(false)}
        />
      )}
      {selected && (
        <PostModal
          key={selected.id}
          post={selected}
          configured={status.data?.configured ?? false}
          onClose={() => setSelected(null)}
        />
      )}
    </div>
  )
}

function NewPostModal({ maxBytes, onClose }: { maxBytes: number; onClose: () => void }) {
  const { t } = useTranslation()
  const queryClient = useQueryClient()
  const [title, setTitle] = useState('')
  const [caption, setCaption] = useState('')
  const [aiGenerated, setAiGenerated] = useState(true)
  const [publishAt, setPublishAt] = useState(() => defaultPublishAt())
  const [video, setVideo] = useState<File | null>(null)
  const [cover, setCover] = useState<File | null>(null)
  const [errors, setErrors] = useState<Record<string, string>>({})
  const [notice, setNotice] = useState<string | null>(null)

  const create = useMutation({
    mutationFn: createPost,
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: postKeys.all })
      onClose()
    },
    onError: (err) => setNotice(apiErrorText(err)),
  })

  async function readMeta(file: File | undefined) {
    if (!file) return
    const meta = parsePostJson(await file.text())
    if (!meta) {
      setNotice(t('posts.meta_bad'))
      return
    }
    setTitle(meta.title)
    setCaption(meta.caption)
    setAiGenerated(meta.ai_generated)
    setNotice(null)
  }

  function submit() {
    const result = postSchema(maxBytes).safeParse({
      title,
      caption,
      ai_generated: aiGenerated,
      publish_at: publishAt,
      video,
      cover,
    })
    if (!result.success) {
      const next: Record<string, string> = {}
      for (const issue of result.error.issues) {
        const field = String(issue.path[0])
        next[field] ??= issue.message
      }
      setErrors(next)
      return
    }
    setErrors({})
    setNotice(null)
    create.mutate(toFormData(result.data))
  }

  return (
    <Modal
      open
      title={t('posts.new')}
      onClose={onClose}
      dismissible={!create.isPending}
      footer={
        <div className="flex w-full flex-wrap justify-end gap-2">
          <Button variant="ghost" onClick={onClose} disabled={create.isPending}>
            {t('common.cancel')}
          </Button>
          <Button loading={create.isPending} onClick={submit}>
            {t('posts.save_draft')}
          </Button>
        </div>
      }
    >
      <div className="flex flex-col gap-4 text-sm" data-testid="new-post-modal">
        {notice && <Alert tone="error">{notice}</Alert>}
        <FileField
          label={t('posts.meta_file')}
          hint={t('posts.meta_hint')}
          accept="application/json,.json"
          onFile={(file) => void readMeta(file ?? undefined)}
        />
        <FileField
          label={t('posts.video')}
          hint={t('posts.video_hint', { mb: Math.floor(maxBytes / 1048576) })}
          accept="video/mp4,video/quicktime,.mp4,.mov"
          error={errors.video}
          onFile={setVideo}
        />
        <FileField
          label={t('posts.cover')}
          hint={t('posts.cover_hint')}
          accept="image/jpeg,image/png"
          error={errors.cover}
          onFile={setCover}
        />
        <Input
          label={t('posts.field_title')}
          value={title}
          maxLength={120}
          error={errors.title}
          onChange={(event) => setTitle(event.target.value)}
        />
        <CaptionField value={caption} error={errors.caption} onChange={setCaption} />
        <Input
          type="datetime-local"
          label={t('posts.field_time')}
          hint={t('posts.time_hint')}
          value={publishAt}
          error={errors.publish_at}
          onChange={(event) => setPublishAt(event.target.value)}
        />
        <AiToggle checked={aiGenerated} onChange={setAiGenerated} />
      </div>
    </Modal>
  )
}

function PostModal({
  post,
  configured,
  onClose,
}: {
  post: ScheduledPost
  configured: boolean
  onClose: () => void
}) {
  const { t } = useTranslation()
  const queryClient = useQueryClient()
  const editable = canEdit(post.status)
  const [title, setTitle] = useState(post.title)
  const [caption, setCaption] = useState(post.caption)
  const [aiGenerated, setAiGenerated] = useState(post.ai_generated)
  const [publishAt, setPublishAt] = useState(() => toLocalInput(post.publish_at))
  const [confirm, setConfirm] = useState<'approve' | 'cancel' | 'delete' | null>(null)
  const [error, setError] = useState<string | null>(null)

  const done = async () => {
    await queryClient.invalidateQueries({ queryKey: postKeys.all })
    onClose()
  }
  const fail = (err: unknown) => {
    setConfirm(null)
    setError(apiErrorText(err))
  }
  const changed =
    title.trim() !== post.title ||
    caption.trim() !== post.caption ||
    aiGenerated !== post.ai_generated ||
    publishAt !== toLocalInput(post.publish_at)

  const save = useMutation({
    mutationFn: () => {
      const iso = fromLocalInput(publishAt)
      return updatePost(post.id, {
        title: title.trim(),
        caption: caption.trim(),
        ai_generated: aiGenerated,
        ...(iso && iso !== post.publish_at ? { publish_at: iso } : {}),
      })
    },
    onSuccess: done,
    onError: fail,
  })
  const action = useMutation({
    mutationFn: async (kind: 'approve' | 'cancel' | 'delete'): Promise<void> => {
      if (kind === 'approve') await approvePost(post.id)
      else if (kind === 'cancel') await cancelPost(post.id)
      else await deletePost(post.id)
    },
    onSuccess: done,
    onError: fail,
  })
  const pending = save.isPending || action.isPending

  return (
    <>
      <Modal
        open
        title={post.title}
        onClose={onClose}
        dismissible={!pending}
        footer={
          <div className="flex w-full flex-wrap justify-between gap-2">
            <div className="flex flex-wrap gap-2">
              {canDelete(post.status) && (
                <Button variant="ghost" disabled={pending} onClick={() => setConfirm('delete')}>
                  {t('posts.delete')}
                </Button>
              )}
              {canCancel(post.status) && post.status === 'approved' && (
                <Button variant="secondary" disabled={pending} onClick={() => setConfirm('cancel')}>
                  {t('posts.cancel_post')}
                </Button>
              )}
            </div>
            <div className="flex flex-wrap gap-2">
              {editable && (
                <Button
                  variant="secondary"
                  disabled={!changed || pending}
                  loading={save.isPending}
                  onClick={() => save.mutate()}
                >
                  {t('posts.save')}
                </Button>
              )}
              {canApprove(post.status) && (
                <Button
                  disabled={changed || pending || !configured}
                  title={!configured ? t('posts.not_connected') : changed ? t('posts.save_first') : undefined}
                  onClick={() => setConfirm('approve')}
                >
                  {t('posts.approve')}
                </Button>
              )}
            </div>
          </div>
        }
      >
        <div className="flex flex-col gap-4 text-sm" data-testid="post-modal">
          {error && <Alert tone="error">{error}</Alert>}
          {post.status === 'failed' && post.error && <Alert tone="error">{post.error}</Alert>}
          <div className="flex flex-col gap-4 sm:flex-row">
            <video
              src={post.video_url}
              poster={post.cover_url || undefined}
              controls
              preload="metadata"
              className="aspect-[9/16] w-full max-w-[200px] self-center rounded-xl bg-black sm:self-start"
            />
            <dl className="grid flex-1 grid-cols-2 content-start gap-3 rounded-xl bg-subtle p-3">
              <Detail label={t('posts.col_status')}>
                <Badge tone={STATUS_TONE[post.status]} dot>
                  {t(`posts.status_${post.status}`)}
                </Badge>
              </Detail>
              <Detail label={t('posts.col_time')}>{formatDateTime(post.publish_at)}</Detail>
              <Detail label={t('posts.ai_label')}>
                {post.ai_generated ? t('common.yes') : t('common.no')}
              </Detail>
              <Detail label={t('posts.size')}>{formatBytes(post.video_size)}</Detail>
              {post.approved_at && (
                <Detail label={t('posts.approved')}>
                  {formatDateTime(post.approved_at)}
                  {post.approved_by_name && <span className="block text-muted">{post.approved_by_name}</span>}
                </Detail>
              )}
              {post.published_at && (
                <Detail label={t('posts.published')}>{formatDateTime(post.published_at)}</Detail>
              )}
              {post.permalink && (
                <div className="col-span-2">
                  <a
                    href={post.permalink}
                    target="_blank"
                    rel="noreferrer"
                    className="font-medium text-brand-500 hover:underline"
                  >
                    {t('posts.open_instagram')}
                  </a>
                </div>
              )}
            </dl>
          </div>
          {editable ? (
            <>
              <Input
                label={t('posts.field_title')}
                value={title}
                maxLength={120}
                onChange={(event) => setTitle(event.target.value)}
              />
              <CaptionField value={caption} onChange={setCaption} />
              <Input
                type="datetime-local"
                label={t('posts.field_time')}
                hint={t('posts.time_hint')}
                value={publishAt}
                onChange={(event) => setPublishAt(event.target.value)}
              />
              <AiToggle checked={aiGenerated} onChange={setAiGenerated} />
            </>
          ) : (
            <div>
              <p className="text-xs font-medium text-muted">{t('posts.field_caption')}</p>
              <p className="mt-1 whitespace-pre-line">{post.caption}</p>
            </div>
          )}
        </div>
      </Modal>
      <ConfirmDialog
        open={confirm !== null}
        title={confirm ? t(`posts.confirm_${confirm}_title`) : ''}
        tone={confirm === 'approve' ? 'primary' : 'danger'}
        confirmLabel={confirm ? t(`posts.confirm_${confirm}`) : undefined}
        pending={action.isPending}
        onConfirm={() => confirm && action.mutate(confirm)}
        onClose={() => setConfirm(null)}
      >
        {confirm === 'approve' ? (
          <div className="flex flex-col gap-2">
            <p>{t('posts.confirm_approve_text', { time: formatDateTime(post.publish_at) })}</p>
            <p className="text-muted">
              {post.ai_generated ? t('posts.confirm_ai_on') : t('posts.confirm_ai_off')}
            </p>
          </div>
        ) : confirm ? (
          <p>{t(`posts.confirm_${confirm}_text`)}</p>
        ) : null}
      </ConfirmDialog>
    </>
  )
}

function FileField({
  label,
  hint,
  accept,
  error,
  onFile,
}: {
  label: string
  hint: string
  accept: string
  error?: string
  onFile: (file: File | null) => void
}) {
  return (
    <label className="flex flex-col gap-1.5">
      <span className="text-xs font-medium text-muted">{label}</span>
      <input
        type="file"
        accept={accept}
        aria-invalid={error ? true : undefined}
        onChange={(event) => onFile(event.target.files?.[0] ?? null)}
        className={cn(
          fieldClass,
          'h-auto py-2 file:mr-3 file:rounded-lg file:border-0 file:bg-subtle file:px-3 file:py-1 file:text-sm',
          error ? 'border-red-500' : 'border-line',
        )}
      />
      <span className={cn('text-xs', error ? 'text-red-600' : 'text-faint')}>{error ?? hint}</span>
    </label>
  )
}

function CaptionField({
  value,
  error,
  onChange,
}: {
  value: string
  error?: string
  onChange: (value: string) => void
}) {
  const { t } = useTranslation()
  const tags = hashtagCount(value)
  return (
    <div className="flex flex-col gap-1.5">
      <label htmlFor="post-caption" className="text-xs font-medium text-muted">
        {t('posts.field_caption')}
      </label>
      <textarea
        id="post-caption"
        rows={7}
        maxLength={CAPTION_MAX}
        value={value}
        aria-invalid={error ? true : undefined}
        onChange={(event) => onChange(event.target.value)}
        className={cn(fieldClass, 'h-auto py-2', error ? 'border-red-500' : 'border-line')}
      />
      <span className={cn('text-xs', error ? 'text-red-600' : 'text-faint')}>
        {error ??
          t('posts.caption_counter', { chars: value.length, max: CAPTION_MAX, tags, maxTags: HASHTAG_MAX })}
      </span>
    </div>
  )
}

function AiToggle({ checked, onChange }: { checked: boolean; onChange: (value: boolean) => void }) {
  const { t } = useTranslation()
  return (
    <div className="flex items-start justify-between gap-4 rounded-xl border border-line p-3">
      <div>
        <p className="font-medium">{t('posts.ai_label')}</p>
        <p className="text-xs text-muted">{t('posts.ai_hint')}</p>
      </div>
      <Switch checked={checked} onChange={onChange} label={t('posts.ai_label')} />
    </div>
  )
}

function Detail({ label, children }: { label: string; children: ReactNode }) {
  return (
    <div>
      <dt className="text-xs text-muted">{label}</dt>
      <dd>{children}</dd>
    </div>
  )
}

import { useRef, useState, type DragEvent } from 'react'
import { useTranslation } from 'react-i18next'

import { toApiError } from '@/shared/api/errors'
import { errorMessage } from '@/shared/i18n'
import { Alert } from '@/shared/ui/Alert'
import { Button } from '@/shared/ui/Button'
import { cn } from '@/shared/ui/cn'
import { Modal } from '@/shared/ui/Modal'
import { Spinner } from '@/shared/ui/Spinner'
import { StatCard } from '@/shared/ui/StatCard'
import { saveBlob } from '@/shared/utils/download'

import { downloadImportErrors, startImport } from '../api'
import { useImportJob } from '../hooks'

const MAX_BYTES = 10 * 1024 * 1024
const TEMPLATE =
  '﻿kod;nom;narx;tannarx;birlik\nA-001;Daftar 48 varaq;12500;9000;dona\nS-010;Shakar;15000;12000;kg\n'

function validateFile(file: File): string | null {
  const name = file.name.toLowerCase()
  if (name.endsWith('.xls')) return 'products.import_xls'
  if (!name.endsWith('.xlsx') && !name.endsWith('.csv')) return 'products.import_type'
  if (file.size > MAX_BYTES) return 'products.import_size'
  return null
}

export function ImportDialog({ open, onClose }: { open: boolean; onClose: () => void }) {
  return open ? <ImportBody onClose={onClose} /> : null
}

function ImportBody({ onClose }: { onClose: () => void }) {
  const { t } = useTranslation()
  const inputRef = useRef<HTMLInputElement>(null)
  const [dragging, setDragging] = useState(false)
  const [progress, setProgress] = useState<number | null>(null)
  const [jobId, setJobId] = useState<string | null>(null)
  const [error, setError] = useState<string | null>(null)
  const job = useImportJob(jobId)
  const uploading = progress !== null && jobId === null
  const running =
    jobId !== null && (!job.data || job.data.status === 'pending' || job.data.status === 'processing')

  async function upload(file: File) {
    setError(null)
    const problem = validateFile(file)
    if (problem) {
      setError(t(problem as 'products.import_type'))
      return
    }
    setProgress(0)
    try {
      setJobId(await startImport(file, setProgress))
    } catch (err) {
      const apiError = toApiError(err)
      setError(apiError.fields.file?.[0] ?? errorMessage(apiError.code, apiError.message))
      setProgress(null)
    }
  }

  function onDrop(event: DragEvent) {
    event.preventDefault()
    setDragging(false)
    const file = event.dataTransfer.files[0]
    if (file) void upload(file)
  }

  async function downloadErrors() {
    if (!job.data?.errors_url) return
    try {
      saveBlob(await downloadImportErrors(job.data.errors_url), `import-xatolar.csv`)
    } catch (err) {
      setError(errorMessage(toApiError(err).code))
    }
  }

  function reset() {
    setJobId(null)
    setProgress(null)
    setError(null)
  }

  const data = job.data

  return (
    <Modal
      open
      title={t('products.import_title')}
      onClose={onClose}
      size="lg"
      dismissible={!uploading}
      footer={
        <>
          {data?.status === 'done' || data?.status === 'failed' ? (
            <Button variant="secondary" onClick={reset}>
              {t('products.import_another')}
            </Button>
          ) : null}
          <Button onClick={onClose} disabled={uploading}>
            {t('common.close')}
          </Button>
        </>
      }
    >
      <div className="flex flex-col gap-4">
        {error && <Alert tone="error">{error}</Alert>}

        {jobId === null && (
          <>
            <div
              role="button"
              tabIndex={0}
              aria-label={t('products.import_drop')}
              onClick={() => !uploading && inputRef.current?.click()}
              onKeyDown={(event) => {
                if ((event.key === 'Enter' || event.key === ' ') && !uploading) {
                  event.preventDefault()
                  inputRef.current?.click()
                }
              }}
              onDragOver={(event) => {
                event.preventDefault()
                setDragging(true)
              }}
              onDragLeave={() => setDragging(false)}
              onDrop={onDrop}
              className={cn(
                'flex cursor-pointer flex-col items-center justify-center gap-2 rounded-2xl border-2 border-dashed px-4 py-10 text-center transition-colors',
                dragging ? 'border-brand-500 bg-brand-500/10' : 'border-line hover:border-brand-500',
              )}
            >
              {uploading ? (
                <>
                  <Spinner />
                  <p className="text-sm">{t('products.import_uploading', { percent: progress })}</p>
                  <div className="h-2 w-48 overflow-hidden rounded-full bg-subtle">
                    <div className="h-full bg-brand-600 transition-all" style={{ width: `${progress}%` }} />
                  </div>
                </>
              ) : (
                <>
                  <p className="text-base font-semibold">{t('products.import_drop')}</p>
                  <p className="text-sm text-muted">{t('products.import_formats')}</p>
                </>
              )}
            </div>
            <input
              ref={inputRef}
              type="file"
              accept=".xlsx,.csv"
              className="hidden"
              onChange={(event) => {
                const file = event.target.files?.[0]
                if (file) void upload(file)
                event.target.value = ''
              }}
            />
            <div className="rounded-lg bg-subtle p-3 text-sm text-muted">
              <p>{t('products.import_rules')}</p>
              <button
                type="button"
                className="mt-2 font-medium text-brand-600 hover:underline dark:text-brand-100"
                onClick={() => saveBlob(new Blob([TEMPLATE], { type: 'text/csv' }), 'mahsulotlar-namuna.csv')}
              >
                {t('products.import_template')}
              </button>
            </div>
          </>
        )}

        {jobId !== null && running && (
          <div className="flex items-center gap-3 py-6" role="status">
            <Spinner />
            <p className="text-sm">{t('products.import_processing')}</p>
          </div>
        )}

        {data?.status === 'failed' && <Alert tone="error">{data.error_message}</Alert>}

        {data?.status === 'done' && (
          <>
            <Alert tone="success">{t('products.import_done', { file: data.original_name })}</Alert>
            <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
              <StatCard label={t('products.import_total')} value={data.total} />
              <StatCard label={t('products.import_created')} value={data.created} />
              <StatCard label={t('products.import_updated')} value={data.updated} />
              <StatCard label={t('products.import_skipped')} value={data.skipped} />
            </div>
            {data.skipped_rows.length > 0 && (
              <section className="flex flex-col gap-2" data-testid="import-skipped">
                <h3 className="text-sm font-semibold text-red-600 dark:text-red-400">
                  {t('products.import_not_added', { count: data.skipped })}
                </h3>
                <div className="max-h-64 overflow-auto rounded-xl border border-line">
                  <table className="w-full text-left text-xs">
                    <thead className="table-head sticky top-0">
                      <tr>
                        <th className="px-3 py-2">{t('products.import_col_line')}</th>
                        <th className="px-3 py-2">{t('products.code')}</th>
                        <th className="px-3 py-2">{t('products.name')}</th>
                        <th className="px-3 py-2">{t('products.price')}</th>
                        <th className="px-3 py-2">{t('products.import_col_reason')}</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-line">
                      {data.skipped_rows.map((row) => (
                        <tr key={`${row.line}-${row.code}`}>
                          <td className="px-3 py-1.5 tabular-nums">{row.line}</td>
                          <td className="px-3 py-1.5 font-mono">{row.code || '—'}</td>
                          <td className="max-w-48 truncate px-3 py-1.5">{row.name || '—'}</td>
                          <td className="px-3 py-1.5">{row.price || '—'}</td>
                          <td className="px-3 py-1.5 text-red-600 dark:text-red-400">{row.reason}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              </section>
            )}
            {data.errors_url && (
              <div className="flex flex-wrap items-center gap-3">
                <p className="text-sm text-muted">{t('products.import_has_errors')}</p>
                <Button variant="secondary" size="sm" onClick={() => void downloadErrors()}>
                  {t('products.import_errors_download')}
                </Button>
              </div>
            )}
          </>
        )}
      </div>
    </Modal>
  )
}

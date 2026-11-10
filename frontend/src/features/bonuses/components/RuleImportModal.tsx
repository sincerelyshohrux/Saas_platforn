import { useRef, useState } from 'react'
import { useTranslation } from 'react-i18next'

import { toApiError } from '@/shared/api/errors'
import { errorMessage } from '@/shared/i18n'
import { Alert } from '@/shared/ui/Alert'
import { Button } from '@/shared/ui/Button'
import { IconUpload } from '@/shared/ui/icons'
import { Modal } from '@/shared/ui/Modal'
import { saveBlob } from '@/shared/utils/download'

import { useImportRules } from '../hooks'
import type { RuleImportResult } from '../types'

const SAMPLE = "﻿Kod;Nechta olsa;Bonus;Takroriy;Budjet\nA001;10;1;ha;\nA001;50;7;yo'q;100\nB002;5;1;ha;\n"

/** Excel/CSV: one row per product rule. Existing rules with the same product and quantity are replaced. */
export function RuleImportModal({ open, onClose }: { open: boolean; onClose: () => void }) {
  const { t } = useTranslation()
  const mutation = useImportRules()
  const inputRef = useRef<HTMLInputElement>(null)
  const [result, setResult] = useState<RuleImportResult | null>(null)
  const [error, setError] = useState<string | null>(null)

  async function upload(file: File | undefined) {
    if (!file) return
    setError(null)
    setResult(null)
    try {
      setResult(await mutation.mutateAsync(file))
    } catch (err) {
      const apiError = toApiError(err)
      setError(apiError.fields.file?.join(' ') ?? errorMessage(apiError.code, apiError.message))
    }
  }

  function close() {
    setResult(null)
    setError(null)
    onClose()
  }

  return (
    <Modal
      open={open}
      title={t('bonuses.import_title')}
      onClose={close}
      dismissible={!mutation.isPending}
      footer={<Button onClick={close}>{t('common.close')}</Button>}
    >
      <div className="flex flex-col gap-4 text-sm">
        <p className="text-muted">{t('bonuses.import_intro')}</p>
        <div className="overflow-x-auto rounded-xl border border-line">
          <table className="w-full text-left text-xs">
            <thead className="table-head">
              <tr>
                {['Kod', 'Nechta olsa', 'Bonus', 'Takroriy', 'Budjet'].map((head) => (
                  <th key={head} className="px-3 py-2">
                    {head}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody className="divide-y divide-line font-mono">
              <tr>
                <td className="px-3 py-1.5">A001</td>
                <td className="px-3 py-1.5">10</td>
                <td className="px-3 py-1.5">1</td>
                <td className="px-3 py-1.5">ha</td>
                <td className="px-3 py-1.5" />
              </tr>
              <tr>
                <td className="px-3 py-1.5">A001</td>
                <td className="px-3 py-1.5">50</td>
                <td className="px-3 py-1.5">7</td>
                <td className="px-3 py-1.5">yo'q</td>
                <td className="px-3 py-1.5">100</td>
              </tr>
            </tbody>
          </table>
        </div>
        <div className="flex flex-wrap gap-2">
          <input
            ref={inputRef}
            type="file"
            accept=".xlsx,.csv"
            className="hidden"
            onChange={(event) => {
              void upload(event.target.files?.[0])
              event.target.value = ''
            }}
          />
          <Button loading={mutation.isPending} onClick={() => inputRef.current?.click()}>
            <IconUpload size={16} /> {t('bonuses.import_choose')}
          </Button>
          <Button
            variant="secondary"
            onClick={() =>
              saveBlob(new Blob([SAMPLE], { type: 'text/csv;charset=utf-8' }), 'bonus-namuna.csv')
            }
          >
            {t('bonuses.import_sample')}
          </Button>
        </div>
        {error && <Alert tone="error">{error}</Alert>}
        {result && (
          <div className="flex flex-col gap-2" data-testid="import-result">
            <Alert tone={result.created > 0 ? 'success' : 'info'}>
              {t('bonuses.import_done', {
                total: result.total,
                created: result.created,
                replaced: result.replaced,
                errors: result.errors.length,
              })}
            </Alert>
            {result.errors.length > 0 && (
              <ul className="max-h-48 overflow-y-auto rounded-xl border border-line text-xs">
                {result.errors.map((row) => (
                  <li key={`${row.line}-${row.reason}`} className="border-b border-line px-3 py-1.5">
                    {t('bonuses.import_line', { line: row.line })} {row.code && <b>{row.code}</b>} —{' '}
                    {row.reason}
                  </li>
                ))}
              </ul>
            )}
          </div>
        )}
      </div>
    </Modal>
  )
}

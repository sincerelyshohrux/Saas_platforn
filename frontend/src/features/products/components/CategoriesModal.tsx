import { useState } from 'react'
import { useTranslation } from 'react-i18next'

import { toApiError } from '@/shared/api/errors'
import { errorMessage } from '@/shared/i18n'
import { Alert } from '@/shared/ui/Alert'
import { Button } from '@/shared/ui/Button'
import { Input } from '@/shared/ui/Input'
import { Modal } from '@/shared/ui/Modal'
import { Skeleton } from '@/shared/ui/Skeleton'

import { useCategories, useDeleteCategory, useSaveCategory } from '../hooks'
import type { Category } from '../types'

/** Add, rename and delete product categories in one place. */
export function CategoriesModal({ open, onClose }: { open: boolean; onClose: () => void }) {
  const { t } = useTranslation()
  const categories = useCategories(open)
  const save = useSaveCategory()
  const remove = useDeleteCategory()
  const [name, setName] = useState('')
  const [editing, setEditing] = useState<{ id: string; name: string } | null>(null)
  const [error, setError] = useState<string | null>(null)

  function fail(err: unknown) {
    const apiError = toApiError(err)
    setError(apiError.fields.name?.join(' ') ?? errorMessage(apiError.code, apiError.message))
  }

  async function add() {
    if (!name.trim()) return
    setError(null)
    try {
      await save.mutateAsync({ id: null, name: name.trim() })
      setName('')
    } catch (err) {
      fail(err)
    }
  }

  async function rename() {
    if (!editing || !editing.name.trim()) return
    setError(null)
    try {
      await save.mutateAsync({ id: editing.id, name: editing.name.trim() })
      setEditing(null)
    } catch (err) {
      fail(err)
    }
  }

  async function onDelete(category: Category) {
    setError(null)
    try {
      await remove.mutateAsync(category.id)
    } catch (err) {
      fail(err)
    }
  }

  return (
    <Modal open={open} title={t('products.categories_title')} onClose={onClose}>
      <div className="flex flex-col gap-4">
        <p className="text-sm text-muted">{t('products.categories_hint')}</p>
        {error && <Alert tone="error">{error}</Alert>}
        <form
          className="flex items-end gap-2"
          onSubmit={(event) => {
            event.preventDefault()
            void add()
          }}
        >
          <div className="flex-1">
            <Input
              label={t('products.category_new')}
              placeholder={t('products.category_placeholder')}
              value={name}
              maxLength={100}
              onChange={(event) => setName(event.target.value)}
            />
          </div>
          <Button type="submit" loading={save.isPending && !editing} disabled={!name.trim()}>
            {t('products.category_add')}
          </Button>
        </form>

        <ul className="flex max-h-80 flex-col divide-y divide-line overflow-y-auto rounded-xl border border-line">
          {categories.isPending ? (
            <li className="p-3">
              <Skeleton className="h-6" />
            </li>
          ) : (categories.data ?? []).length === 0 ? (
            <li className="p-4 text-center text-sm text-faint">{t('products.categories_empty')}</li>
          ) : (
            (categories.data ?? []).map((category) => (
              <li key={category.id} className="flex items-center gap-2 px-3 py-2">
                {editing?.id === category.id ? (
                  <form
                    className="flex flex-1 items-center gap-2"
                    onSubmit={(event) => {
                      event.preventDefault()
                      void rename()
                    }}
                  >
                    <div className="flex-1">
                      <Input
                        aria-label={t('products.category')}
                        value={editing.name}
                        maxLength={100}
                        autoFocus
                        onChange={(event) => setEditing({ id: category.id, name: event.target.value })}
                      />
                    </div>
                    <Button type="submit" size="sm" loading={save.isPending}>
                      {t('common.save')}
                    </Button>
                    <Button size="sm" variant="ghost" onClick={() => setEditing(null)}>
                      {t('common.cancel')}
                    </Button>
                  </form>
                ) : (
                  <>
                    <span className="flex-1 truncate text-sm font-medium">{category.name}</span>
                    <span className="text-xs text-faint tabular-nums">
                      {t('products.count', { count: category.products_count })}
                    </span>
                    <Button
                      size="sm"
                      variant="ghost"
                      onClick={() => setEditing({ id: category.id, name: category.name })}
                    >
                      {t('products.edit')}
                    </Button>
                    <Button
                      size="sm"
                      variant="ghost"
                      className="text-red-600 dark:text-red-400"
                      disabled={remove.isPending}
                      onClick={() => void onDelete(category)}
                    >
                      {t('products.category_delete')}
                    </Button>
                  </>
                )}
              </li>
            ))
          )}
        </ul>
      </div>
    </Modal>
  )
}

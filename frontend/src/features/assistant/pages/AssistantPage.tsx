import { useMutation, useQuery } from '@tanstack/react-query'
import { useState } from 'react'
import { useTranslation } from 'react-i18next'

import { toApiError } from '@/shared/api/errors'
import { errorMessage } from '@/shared/i18n'
import { Alert } from '@/shared/ui/Alert'
import { Button } from '@/shared/ui/Button'
import { Input } from '@/shared/ui/Input'
import { PageHeader, Panel } from '@/shared/ui/PageHeader'
import { IconSearch, IconSparkle } from '@/shared/ui/icons'
import { formatDateTime } from '@/shared/utils/date'

import {
  QUICK_INTENTS,
  askQuick,
  assistantKeys,
  getAssistantState,
  lookupCustomer,
  type Answer,
  type QuickIntent,
} from '../api'
import { AnswerBody } from '../components/AnswerCard'

interface Entry {
  id: number
  title: string
  at: string
  answer: Answer
}

const MAX_ENTRIES = 8

export default function AssistantPage() {
  const { t } = useTranslation()
  const state = useQuery({ queryKey: assistantKeys.state, queryFn: getAssistantState })
  const [entries, setEntries] = useState<Entry[]>([])
  const [query, setQuery] = useState('')
  const [error, setError] = useState<string | null>(null)

  function push(title: string, answer: Answer) {
    setEntries((list) =>
      [{ id: Date.now(), title, at: new Date().toISOString(), answer }, ...list].slice(0, MAX_ENTRIES),
    )
  }

  function fail(cause: unknown) {
    const apiError = toApiError(cause)
    setError(Object.values(apiError.fields).flat()[0] ?? errorMessage(apiError.code, apiError.message))
  }

  const quick = useMutation({
    mutationFn: askQuick,
    onMutate: () => setError(null),
    onSuccess: (answer, intent) => push(t(`assistant.q_${intent}`), answer),
    onError: fail,
  })
  const customer = useMutation({
    mutationFn: lookupCustomer,
    onMutate: () => setError(null),
    onSuccess: (answer, text) => push(t('assistant.customer_title', { query: text }), answer),
    onError: fail,
  })

  const configured = state.data?.configured ?? false

  return (
    <div className="flex flex-col gap-6">
      <PageHeader title={t('assistant.title')} subtitle={t('assistant.subtitle')} />

      <Panel title={t('assistant.quick_title')} subtitle={t('assistant.quick_subtitle')}>
        <div className="grid gap-2 px-5 pb-5 sm:grid-cols-2 lg:grid-cols-3" data-testid="quick-intents">
          {QUICK_INTENTS.map((intent: QuickIntent) => (
            <button
              key={intent}
              type="button"
              disabled={quick.isPending}
              onClick={() => quick.mutate(intent)}
              className="flex items-center gap-2 rounded-xl border border-line bg-surface px-3 py-2.5 text-left text-sm font-medium transition hover:border-brand-500 hover:bg-subtle disabled:opacity-60"
            >
              <IconSparkle className="shrink-0 text-brand-500" />
              {t(`assistant.q_${intent}`)}
            </button>
          ))}
        </div>
        <form
          className="flex items-end gap-2 border-t border-line px-5 py-4"
          onSubmit={(event) => {
            event.preventDefault()
            const text = query.trim()
            if (text.length >= 2) customer.mutate(text)
          }}
        >
          <div className="flex-1">
            <Input
              label={t('assistant.customer_label')}
              placeholder={t('assistant.customer_placeholder')}
              maxLength={100}
              value={query}
              onChange={(event) => setQuery(event.target.value)}
            />
          </div>
          <Button
            type="submit"
            variant="secondary"
            loading={customer.isPending}
            disabled={query.trim().length < 2}
          >
            <IconSearch />
            {t('assistant.find')}
          </Button>
        </form>
      </Panel>

      <Panel title={t('assistant.free_title')}>
        <div className="flex flex-col gap-3 px-5 pb-5">
          {!state.isLoading && !configured && <Alert tone="info">{t('assistant.not_connected')}</Alert>}
          <textarea
            rows={2}
            disabled={!configured}
            className="rounded-xl border border-line bg-field p-3 text-sm outline-none focus:border-brand-500 disabled:cursor-not-allowed disabled:opacity-60"
            placeholder={t('assistant.free_placeholder')}
            data-testid="free-question"
          />
        </div>
      </Panel>

      {error && <Alert tone="error">{error}</Alert>}

      <div className="flex flex-col gap-4" aria-live="polite" data-testid="answers">
        {entries.map((entry) => (
          <Panel key={entry.id} title={entry.title} subtitle={formatDateTime(entry.at)}>
            <div className="px-5 pb-5">
              <AnswerBody answer={entry.answer} />
            </div>
          </Panel>
        ))}
      </div>
    </div>
  )
}

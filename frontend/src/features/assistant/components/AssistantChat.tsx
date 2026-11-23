import { useMutation } from '@tanstack/react-query'
import { useEffect, useRef, useState } from 'react'
import { useTranslation } from 'react-i18next'

import { toApiError } from '@/shared/api/errors'
import { errorMessage } from '@/shared/i18n'
import { Alert } from '@/shared/ui/Alert'
import { Button } from '@/shared/ui/Button'
import { Spinner } from '@/shared/ui/Spinner'
import { cn } from '@/shared/ui/cn'
import { IconSparkle } from '@/shared/ui/icons'

import type { ChatTurn } from '../api'

interface Props {
  disabled: boolean
  ask: (question: string, history: ChatTurn[]) => Promise<{ answer: string }>
}

const EXAMPLES = ['ex1', 'ex2', 'ex3'] as const

/** Free-text chat with the AI: the earlier turns go along so follow-up questions keep their context. */
export function AssistantChat({ disabled, ask }: Props) {
  const { t } = useTranslation()
  const [turns, setTurns] = useState<ChatTurn[]>([])
  const [draft, setDraft] = useState('')
  const [error, setError] = useState<string | null>(null)
  const bottom = useRef<HTMLDivElement>(null)

  const mutation = useMutation({
    mutationFn: ({ question, history }: { question: string; history: ChatTurn[] }) => ask(question, history),
    onMutate: () => setError(null),
    onSuccess: ({ answer }) => setTurns((list) => [...list, { role: 'assistant', content: answer }]),
    onError: (cause, { question }) => {
      // Drop the unanswered question and give it back, so it can be sent again unchanged.
      setTurns((list) => list.slice(0, -1))
      setDraft(question)
      const apiError = toApiError(cause)
      setError(Object.values(apiError.fields).flat()[0] ?? errorMessage(apiError.code, apiError.message))
    },
  })

  useEffect(() => {
    bottom.current?.scrollIntoView?.({ block: 'nearest' })
  }, [turns.length, mutation.isPending])

  function send(text: string) {
    const question = text.trim()
    if (disabled || mutation.isPending || question.length < 2) return
    const history = turns
    setTurns((list) => [...list, { role: 'user', content: question }])
    setDraft('')
    mutation.mutate({ question, history })
  }

  function reset() {
    setTurns([])
    setError(null)
    mutation.reset()
  }

  return (
    <div className="flex flex-col gap-3" data-testid="assistant-chat">
      {turns.length === 0 && !disabled && (
        <div className="flex flex-wrap items-center gap-2 text-sm">
          <span className="text-muted">{t('assistant.examples')}</span>
          {EXAMPLES.map((key) => (
            <button
              key={key}
              type="button"
              onClick={() => send(t(`assistant.${key}`))}
              className="rounded-full border border-line bg-surface px-3 py-1 text-xs font-medium transition hover:border-brand-500 hover:bg-subtle"
            >
              {t(`assistant.${key}`)}
            </button>
          ))}
        </div>
      )}

      {turns.length > 0 && (
        <div className="flex max-h-[28rem] flex-col gap-3 overflow-y-auto pr-1" aria-live="polite">
          {turns.map((turn, index) => (
            <div
              key={index}
              className={cn('flex', turn.role === 'user' ? 'justify-end' : 'justify-start')}
              data-testid={`chat-${turn.role}`}
            >
              <div
                className={cn(
                  'max-w-[85%] whitespace-pre-line rounded-2xl px-4 py-2.5 text-sm leading-relaxed',
                  turn.role === 'user'
                    ? 'rounded-br-md bg-brand-600 text-white'
                    : 'rounded-bl-md border border-line bg-subtle',
                )}
              >
                {turn.role === 'assistant' && (
                  <div className="mb-1 flex items-center gap-1 text-xs font-semibold text-brand-600 dark:text-brand-400">
                    <IconSparkle /> {t('assistant.ai')}
                  </div>
                )}
                {turn.content}
              </div>
            </div>
          ))}
          {mutation.isPending && (
            <div className="flex items-center gap-2 text-sm text-muted">
              <Spinner /> {t('assistant.thinking')}
            </div>
          )}
          <div ref={bottom} />
        </div>
      )}

      {error && <Alert tone="error">{error}</Alert>}

      <form
        className="flex items-end gap-2"
        onSubmit={(event) => {
          event.preventDefault()
          send(draft)
        }}
      >
        <textarea
          rows={2}
          maxLength={500}
          disabled={disabled}
          value={draft}
          onChange={(event) => setDraft(event.target.value)}
          onKeyDown={(event) => {
            if (event.key === 'Enter' && !event.shiftKey && !event.nativeEvent.isComposing) {
              event.preventDefault()
              send(draft)
            }
          }}
          className="min-h-[3rem] flex-1 resize-y rounded-xl border border-line bg-field p-3 text-sm outline-none focus:border-brand-500 disabled:cursor-not-allowed disabled:opacity-60"
          placeholder={t('assistant.free_placeholder')}
          aria-label={t('assistant.free_title')}
          data-testid="free-question"
        />
        <Button type="submit" loading={mutation.isPending} disabled={disabled || draft.trim().length < 2}>
          {t('assistant.ask')}
        </Button>
      </form>

      <div className="flex flex-wrap items-center justify-between gap-2 text-xs text-muted">
        <span>
          {t('assistant.free_hint')} · {t('assistant.read_only')}
        </span>
        {turns.length > 0 && (
          <Button variant="ghost" size="sm" onClick={reset} disabled={mutation.isPending}>
            {t('assistant.new_chat')}
          </Button>
        )}
      </div>
    </div>
  )
}

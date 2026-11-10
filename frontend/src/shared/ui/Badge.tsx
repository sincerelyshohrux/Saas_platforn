import type { ReactNode } from 'react'

import { cn } from './cn'

type Tone = 'neutral' | 'success' | 'warning' | 'danger' | 'info'

const TONES: Record<Tone, string> = {
  neutral: 'bg-subtle text-muted ring-line',
  success: 'bg-emerald-500/12 text-emerald-700 ring-emerald-500/25 dark:text-emerald-300',
  warning: 'bg-amber-500/12 text-amber-700 ring-amber-500/25 dark:text-amber-300',
  danger: 'bg-red-500/12 text-red-700 ring-red-500/25 dark:text-red-300',
  info: 'bg-brand-500/12 text-brand-700 ring-brand-500/25 dark:text-brand-300',
}

const DOTS: Record<Tone, string> = {
  neutral: 'bg-faint',
  success: 'bg-emerald-500',
  warning: 'bg-amber-500',
  danger: 'bg-red-500',
  info: 'bg-brand-500',
}

export function Badge({
  tone = 'neutral',
  dot = false,
  children,
}: {
  tone?: Tone
  dot?: boolean
  children: ReactNode
}) {
  return (
    <span
      className={cn(
        'inline-flex items-center gap-1.5 rounded-full px-2 py-0.5 text-xs font-medium whitespace-nowrap ring-1 ring-inset',
        TONES[tone],
      )}
    >
      {dot && <span aria-hidden="true" className={cn('size-1.5 rounded-full', DOTS[tone])} />}
      {children}
    </span>
  )
}

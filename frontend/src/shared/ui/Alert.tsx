import type { ReactNode } from 'react'

import { cn } from './cn'

type Tone = 'error' | 'warning' | 'info' | 'success'

const TONES: Record<Tone, string> = {
  error: 'border-red-500/30 bg-red-500/10 text-red-700 dark:text-red-200',
  warning: 'border-amber-500/30 bg-amber-500/10 text-amber-800 dark:text-amber-200',
  info: 'border-brand-500/30 bg-brand-500/10 text-brand-700 dark:text-brand-300',
  success: 'border-emerald-500/30 bg-emerald-500/10 text-emerald-800 dark:text-emerald-200',
}

export function Alert({ tone = 'info', children }: { tone?: Tone; children: ReactNode }) {
  return (
    <div
      role={tone === 'error' ? 'alert' : 'status'}
      className={cn('rounded-xl border px-3 py-2 text-sm', TONES[tone])}
    >
      {children}
    </div>
  )
}

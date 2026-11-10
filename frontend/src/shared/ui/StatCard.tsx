import type { ReactNode } from 'react'

import { cn } from './cn'
import { Skeleton } from './Skeleton'
import { Sparkline } from './Sparkline'

/** KPI card: label, big value, optional delta badge (null = hidden), hint and sparkline. */
export function StatCard({
  label,
  value,
  loading,
  hint,
  icon,
  deltaPct,
  trend,
  tone = 'default',
  onClick,
}: {
  label: string
  value: ReactNode
  loading?: boolean
  hint?: string
  icon?: ReactNode
  deltaPct?: number | null
  trend?: readonly number[]
  tone?: 'default' | 'warning' | 'danger'
  onClick?: () => void
}) {
  const body = (
    <>
      <div className="flex items-start justify-between gap-3">
        <p className="line-clamp-2 text-[11px] font-medium tracking-wide text-muted uppercase sm:text-xs">
          {label}
        </p>
        {icon && (
          <span className="hidden size-8 shrink-0 items-center justify-center rounded-xl border border-line bg-subtle text-muted sm:flex">
            {icon}
          </span>
        )}
      </div>
      {loading ? (
        <Skeleton className="mt-3 h-8 w-24" />
      ) : (
        <p
          className={cn(
            'mt-2 truncate text-lg font-semibold tracking-tight tabular-nums sm:text-2xl',
            tone === 'warning' && 'text-amber-600 dark:text-amber-400',
            tone === 'danger' && 'text-red-600 dark:text-red-400',
          )}
        >
          {value}
        </p>
      )}
      <div className="mt-2 flex items-end justify-between gap-3">
        <div className="flex items-center gap-2 text-xs text-muted">
          {deltaPct !== undefined && deltaPct !== null && (
            <span
              className={cn(
                'rounded-full px-1.5 py-0.5 font-medium',
                deltaPct >= 0
                  ? 'bg-emerald-500/12 text-emerald-600 dark:text-emerald-300'
                  : 'bg-red-500/12 text-red-600 dark:text-red-300',
              )}
            >
              {deltaPct >= 0 ? '▲' : '▼'} {Math.abs(deltaPct).toFixed(1)}%
            </span>
          )}
          {hint && <span>{hint}</span>}
        </div>
        {trend && <Sparkline values={trend} className="shrink-0 text-brand-500" width={96} height={30} />}
      </div>
    </>
  )

  const className = 'card relative min-w-0 overflow-hidden p-3 text-left sm:p-4'
  return onClick ? (
    <button type="button" onClick={onClick} className={cn(className, 'transition hover:border-brand-500/50')}>
      {body}
    </button>
  ) : (
    <div className={className}>{body}</div>
  )
}

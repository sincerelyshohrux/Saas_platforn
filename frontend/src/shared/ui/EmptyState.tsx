import type { ReactNode } from 'react'

export function EmptyState({
  title,
  text,
  action,
  icon,
}: {
  title: string
  text?: string
  action?: ReactNode
  icon?: ReactNode
}) {
  return (
    <div className="flex flex-col items-center justify-center gap-2 px-4 py-12 text-center">
      {icon && (
        <div className="mb-1 flex size-12 items-center justify-center rounded-2xl border border-line bg-subtle text-muted">
          {icon}
        </div>
      )}
      <p className="text-base font-semibold">{title}</p>
      {text && <p className="max-w-md text-sm text-muted">{text}</p>}
      {action && <div className="mt-2">{action}</div>}
    </div>
  )
}

import { forwardRef, useId, type InputHTMLAttributes } from 'react'

import { cn } from './cn'

export interface InputProps extends InputHTMLAttributes<HTMLInputElement> {
  label?: string
  error?: string
  hint?: string
}

export const fieldClass =
  'h-10 rounded-xl border bg-field px-3 text-sm text-fg placeholder:text-faint transition-colors focus:border-brand-500 focus:outline-none focus:ring-2 focus:ring-brand-500/25 disabled:opacity-60'

/**
 * forwardRef is REQUIRED: react-hook-form's register() attaches a ref; without it every form reads empty values.
 */
export const Input = forwardRef<HTMLInputElement, InputProps>(function Input(
  { label, error, hint, id, className, ...rest },
  ref,
) {
  const autoId = useId()
  const inputId = id ?? autoId
  const describedBy = error ? `${inputId}-error` : hint ? `${inputId}-hint` : undefined

  return (
    <div className="flex flex-col gap-1.5">
      {label && (
        <label htmlFor={inputId} className="text-xs font-medium text-muted">
          {label}
        </label>
      )}
      <input
        ref={ref}
        id={inputId}
        aria-invalid={error ? true : undefined}
        aria-describedby={describedBy}
        className={cn(fieldClass, error ? 'border-red-500' : 'border-line', className)}
        {...rest}
      />
      {error ? (
        <p id={`${inputId}-error`} className="text-xs text-red-500 dark:text-red-400">
          {error}
        </p>
      ) : (
        hint && (
          <p id={`${inputId}-hint`} className="text-xs text-faint">
            {hint}
          </p>
        )
      )}
    </div>
  )
})

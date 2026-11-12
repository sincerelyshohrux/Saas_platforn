import { forwardRef, useId, useState } from 'react'
import { useTranslation } from 'react-i18next'

import { cn } from './cn'
import { IconEye, IconEyeOff } from './icons'
import { fieldClass, type InputProps } from './Input'

/** Password field with an eye button that shows/hides the typed text. forwardRef for react-hook-form. */
export const PasswordInput = forwardRef<HTMLInputElement, Omit<InputProps, 'type'>>(function PasswordInput(
  { label, error, hint, id, className, ...rest },
  ref,
) {
  const { t } = useTranslation()
  const [visible, setVisible] = useState(false)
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
      <div className="relative">
        <input
          ref={ref}
          id={inputId}
          type={visible ? 'text' : 'password'}
          autoCapitalize="none"
          spellCheck={false}
          aria-invalid={error ? true : undefined}
          aria-describedby={describedBy}
          className={cn(fieldClass, 'w-full pr-11', error ? 'border-red-500' : 'border-line', className)}
          {...rest}
        />
        <button
          type="button"
          className="absolute inset-y-0 right-0 flex w-10 items-center justify-center rounded-r-xl text-muted hover:text-fg focus-visible:outline-2 focus-visible:outline-brand-500"
          onClick={() => setVisible((value) => !value)}
          aria-pressed={visible}
          aria-label={visible ? t('auth.hide_password') : t('auth.show_password')}
          title={visible ? t('auth.hide_password') : t('auth.show_password')}
        >
          {visible ? <IconEyeOff /> : <IconEye />}
        </button>
      </div>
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

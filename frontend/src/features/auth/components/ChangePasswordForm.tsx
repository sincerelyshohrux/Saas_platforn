import { useState } from 'react'
import { useTranslation } from 'react-i18next'

import { applyFieldErrors, toApiError } from '@/shared/api/errors'
import { errorMessage } from '@/shared/i18n'
import { Alert } from '@/shared/ui/Alert'
import { Button } from '@/shared/ui/Button'
import { PasswordInput } from '@/shared/ui/PasswordInput'

import { changePassword, fetchMe } from '../api'
import { checkPassword, isStrong } from '../passwordRules'
import { useAuthStore } from '../store'
import { PasswordChecklist } from './PasswordChecklist'

type Field = 'old_password' | 'new_password' | 'confirm_password'

/**
 * Change password with a live strength checklist. Submit stays disabled until every rule passes;
 * the backend validates the same rules again.
 */
export function ChangePasswordForm({ onDone, submitLabel }: { onDone: () => void; submitLabel?: string }) {
  const { t } = useTranslation()
  const user = useAuthStore((state) => state.user)
  const [values, setValues] = useState<Record<Field, string>>({
    old_password: '',
    new_password: '',
    confirm_password: '',
  })
  const [errors, setErrors] = useState<Partial<Record<Field, string>>>({})
  const [formError, setFormError] = useState<string | null>(null)
  const [pending, setPending] = useState(false)

  const results = checkPassword(values.new_password, {
    username: user?.username,
    fullName: user?.full_name,
    oldPassword: values.old_password,
  })
  const strong = isStrong(results)
  const matches = values.confirm_password !== '' && values.confirm_password === values.new_password
  const canSubmit = values.old_password !== '' && strong && matches && !pending
  // Why the button is disabled, in words — a greyed-out button alone is easy to misread.
  const blockers = [
    values.old_password === '' && t('auth.need_old_password'),
    !strong &&
      t('password.still_missing', {
        rules: results
          .filter((rule) => !rule.ok)
          .map((rule) => t(`password.rule_${rule.key}`))
          .join(', '),
      }),
    strong && !matches && t('auth.need_confirm'),
  ].filter(Boolean) as string[]

  function update(field: Field, value: string) {
    setValues((previous) => ({ ...previous, [field]: value }))
    setErrors((previous) => ({ ...previous, [field]: undefined }))
  }

  async function submit() {
    if (!canSubmit) return
    setFormError(null)
    setPending(true)
    try {
      const access = await changePassword(values.old_password, values.new_password)
      const store = useAuthStore.getState()
      store.setAccessToken(access)
      store.setSession(access, await fetchMe())
      setValues({ old_password: '', new_password: '', confirm_password: '' })
      onDone()
    } catch (error) {
      const apiError = toApiError(error)
      const collected: Partial<Record<Field, string>> = {}
      const unmatched = applyFieldErrors(
        apiError,
        (name, { message }) => {
          collected[name as Field] = message
        },
        ['old_password', 'new_password'] as const,
      )
      setErrors(collected)
      if (apiError.code !== 'validation_error' || unmatched.length) {
        setFormError(unmatched[0] ?? errorMessage(apiError.code, apiError.message))
      }
    } finally {
      setPending(false)
    }
  }

  return (
    <form
      className="flex flex-col gap-4"
      noValidate
      onSubmit={(event) => {
        event.preventDefault()
        void submit()
      }}
    >
      {formError && <Alert tone="error">{formError}</Alert>}
      {/* Hidden username helps password managers store the new password for the right account. */}
      <input
        type="text"
        name="username"
        autoComplete="username"
        value={user?.username ?? ''}
        readOnly
        hidden
      />
      <PasswordInput
        label={t('auth.old_password')}
        autoComplete="current-password"
        value={values.old_password}
        onChange={(event) => update('old_password', event.target.value)}
        error={errors.old_password}
      />
      <PasswordInput
        label={t('auth.new_password')}
        autoComplete="new-password"
        value={values.new_password}
        onChange={(event) => update('new_password', event.target.value)}
        error={errors.new_password}
      />
      <PasswordChecklist results={results} typed={values.new_password !== ''} />
      <PasswordInput
        label={t('auth.confirm_password')}
        autoComplete="new-password"
        value={values.confirm_password}
        onChange={(event) => update('confirm_password', event.target.value)}
        error={values.confirm_password && !matches ? t('auth.password_mismatch') : errors.confirm_password}
      />
      <Button
        type="submit"
        disabled={!canSubmit}
        loading={pending}
        className="w-full sm:w-auto sm:self-start"
      >
        {submitLabel ?? t('auth.change_submit')}
      </Button>
      {!pending && values.new_password !== '' && blockers.length > 0 && (
        <ul className="flex flex-col gap-0.5 text-xs text-amber-600 dark:text-amber-400" aria-live="polite">
          {blockers.map((text) => (
            <li key={text}>{text}</li>
          ))}
        </ul>
      )}
    </form>
  )
}

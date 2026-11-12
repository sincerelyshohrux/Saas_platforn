import { useState } from 'react'
import { useTranslation } from 'react-i18next'

import { TempPasswordView } from '@/features/admin/components/TempPasswordView'
import { useAuthStore } from '@/features/auth/store'
import { toApiError } from '@/shared/api/errors'
import { errorMessage } from '@/shared/i18n'
import { Alert } from '@/shared/ui/Alert'
import { Button } from '@/shared/ui/Button'
import { Input } from '@/shared/ui/Input'
import { Modal } from '@/shared/ui/Modal'

import type { FieldUserBase } from '../api'
import { useCreateAgent, useResetAgentPassword, useUpdateAgent } from '../hooks'
import type { Agent } from '../types'

const USERNAME_RE = /^[A-Za-z0-9_.-]{3,150}$/

/** Create (agent = null → one-time password shown once) or edit name/phone. */
export function AgentFormModal({
  open,
  agent,
  onClose,
  base = 'agents',
}: {
  open: boolean
  agent: Agent | null
  onClose: () => void
  base?: FieldUserBase
}) {
  return open ? <AgentForm key={agent?.id ?? 'new'} agent={agent} onClose={onClose} base={base} /> : null
}

function AgentForm({
  agent,
  onClose,
  base,
}: {
  agent: Agent | null
  onClose: () => void
  base: FieldUserBase
}) {
  const { t } = useTranslation()
  const shopName = useAuthStore((state) => state.user?.shop_name ?? '')
  const create = useCreateAgent(base)
  const update = useUpdateAgent(base)
  const isDriver = base === 'drivers'
  const pending = create.isPending || update.isPending
  const [username, setUsername] = useState(agent?.username ?? '')
  const [fullName, setFullName] = useState(agent?.full_name ?? '')
  const [phone, setPhone] = useState(agent?.phone ?? '')
  const [errors, setErrors] = useState<Record<string, string>>({})
  const [formError, setFormError] = useState<string | null>(null)
  const [created, setCreated] = useState<{ username: string; password: string } | null>(null)

  async function submit() {
    setFormError(null)
    if (!agent && !USERNAME_RE.test(username.trim())) {
      setErrors({ username: t('agents.v_username') })
      return
    }
    setErrors({})
    try {
      if (agent) {
        await update.mutateAsync({ id: agent.id, input: { full_name: fullName.trim(), phone: phone.trim() } })
        onClose()
      } else {
        const result = await create.mutateAsync({
          username: username.trim(),
          full_name: fullName.trim(),
          phone: phone.trim(),
        })
        setCreated({ username: result.agent.username, password: result.temp_password })
      }
    } catch (error) {
      const apiError = toApiError(error)
      const fieldErrors = Object.fromEntries(
        Object.entries(apiError.fields).map(([name, messages]) => [name, messages.join(' ')]),
      )
      setErrors(fieldErrors)
      if (Object.keys(fieldErrors).length === 0) setFormError(errorMessage(apiError.code, apiError.message))
    }
  }

  if (created) {
    return (
      <Modal
        open
        title={t(isDriver ? 'delivery.driver_created_title' : 'agents.created_title')}
        onClose={onClose}
        footer={<Button onClick={onClose}>{t('shops.temp_done')}</Button>}
      >
        <TempPasswordView
          intro={t(isDriver ? 'delivery.driver_temp_intro' : 'agents.temp_intro')}
          username={created.username}
          password={created.password}
          shopName={shopName}
          shareHeading={t(isDriver ? 'delivery.driver_share_heading' : 'agents.share_heading')}
        />
      </Modal>
    )
  }

  return (
    <Modal
      open
      title={
        agent
          ? t(isDriver ? 'delivery.driver_edit_title' : 'agents.edit_title')
          : t(isDriver ? 'delivery.driver_create_title' : 'agents.create_title')
      }
      onClose={onClose}
      dismissible={!pending}
      footer={
        <>
          <Button variant="secondary" onClick={onClose} disabled={pending}>
            {t('common.cancel')}
          </Button>
          <Button type="submit" form="agent-form" loading={pending}>
            {t('common.save')}
          </Button>
        </>
      }
    >
      <form
        id="agent-form"
        className="flex flex-col gap-4"
        noValidate
        onSubmit={(event) => {
          event.preventDefault()
          void submit()
        }}
      >
        {formError && <Alert tone="error">{formError}</Alert>}
        <Input
          label={t('auth.username')}
          value={username}
          disabled={Boolean(agent)}
          autoCapitalize="none"
          spellCheck={false}
          hint={agent ? undefined : t('agents.username_hint')}
          error={errors.username}
          onChange={(event) => setUsername(event.target.value)}
        />
        <Input
          label={t('agents.full_name')}
          value={fullName}
          maxLength={150}
          error={errors.full_name}
          onChange={(event) => setFullName(event.target.value)}
        />
        <Input
          label={t('agents.phone')}
          inputMode="tel"
          placeholder="+998 90 123 45 67"
          value={phone}
          error={errors.phone}
          onChange={(event) => setPhone(event.target.value)}
        />
        {!agent && <p className="text-xs text-faint">{t('agents.password_hint')}</p>}
      </form>
    </Modal>
  )
}

/** Confirmation → new one-time password, in one modal. */
export function AgentResetModal({
  agent,
  onClose,
  base = 'agents',
}: {
  agent: Agent | null
  onClose: () => void
  base?: FieldUserBase
}) {
  const { t } = useTranslation()
  const shopName = useAuthStore((state) => state.user?.shop_name ?? '')
  const mutation = useResetAgentPassword(base)
  const isDriver = base === 'drivers'
  const [password, setPassword] = useState<string | null>(null)
  const [error, setError] = useState<string | null>(null)
  if (!agent) return null

  function close() {
    setPassword(null)
    setError(null)
    mutation.reset()
    onClose()
  }

  async function confirm() {
    if (!agent) return
    setError(null)
    try {
      setPassword(await mutation.mutateAsync(agent.id))
      mutation.reset()
    } catch (err) {
      const apiError = toApiError(err)
      setError(errorMessage(apiError.code, apiError.message))
    }
  }

  return (
    <Modal
      open
      title={password ? t('shops.temp_title') : t('shops.reset_title')}
      onClose={close}
      dismissible={!mutation.isPending}
      footer={
        password ? (
          <Button onClick={close}>{t('shops.temp_done')}</Button>
        ) : (
          <>
            <Button variant="secondary" onClick={close} disabled={mutation.isPending}>
              {t('common.cancel')}
            </Button>
            <Button variant="danger" onClick={() => void confirm()} loading={mutation.isPending}>
              {t('shops.reset_submit')}
            </Button>
          </>
        )
      }
    >
      {error && <Alert tone="error">{error}</Alert>}
      {password ? (
        <TempPasswordView
          intro={t(isDriver ? 'delivery.driver_temp_intro' : 'agents.temp_intro')}
          username={agent.username}
          password={password}
          shopName={shopName}
          shareHeading={t(isDriver ? 'delivery.driver_share_heading' : 'agents.share_heading')}
        />
      ) : (
        <p className="text-sm">{t('agents.reset_text', { name: agent.full_name || agent.username })}</p>
      )}
    </Modal>
  )
}

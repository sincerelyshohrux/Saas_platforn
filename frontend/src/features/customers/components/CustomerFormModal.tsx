import { useState } from 'react'
import { useTranslation } from 'react-i18next'
import { Link } from 'react-router'

import { REGIONS, type Region } from '@/features/admin/types'
import { toApiError } from '@/shared/api/errors'
import { errorMessage } from '@/shared/i18n'
import { Alert } from '@/shared/ui/Alert'
import { Button } from '@/shared/ui/Button'
import { Input } from '@/shared/ui/Input'
import { LocationPicker } from '@/shared/ui/LocationPicker'
import { Modal } from '@/shared/ui/Modal'
import { Select } from '@/shared/ui/Select'
import type { LatLng } from '@/shared/utils/geo'
import { compareMoney, formatMoney, parseMoneyInput } from '@/shared/utils/money'
import { normalizePhone } from '@/shared/utils/phone'

import { findCustomersByPhone } from '../api'
import { useCreateCustomer, useUpdateCustomer } from '../hooks'
import type { Customer, CustomerInput } from '../types'

type Field =
  | 'name'
  | 'phone'
  | 'address'
  | 'region'
  | 'telegram_username'
  | 'note'
  | 'latitude'
  | 'longitude'
  | 'credit_limit'
  | 'debt_due_date'

export function CustomerFormModal({
  open,
  customer,
  canEditPrivate,
  onClose,
  onSaved,
}: {
  open: boolean
  customer: Customer | null
  /** Shop admins may set the internal note; agents may not. */
  canEditPrivate: boolean
  onClose: () => void
  onSaved?: (customer: Customer) => void
}) {
  return open ? (
    <CustomerForm
      key={customer?.id ?? 'new'}
      customer={customer}
      canEditPrivate={canEditPrivate}
      onClose={onClose}
      onSaved={onSaved}
    />
  ) : null
}

function CustomerForm({
  customer,
  canEditPrivate,
  onClose,
  onSaved,
}: {
  customer: Customer | null
  canEditPrivate: boolean
  onClose: () => void
  onSaved?: (customer: Customer) => void
}) {
  const { t } = useTranslation()
  const create = useCreateCustomer()
  const update = useUpdateCustomer()
  const pending = create.isPending || update.isPending
  const [values, setValues] = useState({
    name: customer?.name ?? '',
    phone: customer?.phone ?? '',
    address: customer?.address ?? '',
    region: (customer?.region ?? '') as Region | '',
    telegram_username: customer?.telegram_username ?? '',
    note: customer?.note ?? '',
    credit_limit: customer?.credit_limit ? formatMoney(customer.credit_limit, { currency: false }) : '',
    debt_due_date: customer?.debt_due_date ?? '',
  })
  // A due date only means something while the customer owes money.
  const hasDebt = Boolean(customer?.balance && compareMoney(customer.balance, '0') > 0)
  const [location, setLocation] = useState<LatLng | null>(
    customer?.latitude && customer.longitude ? { lat: customer.latitude, lng: customer.longitude } : null,
  )
  const [errors, setErrors] = useState<Partial<Record<Field, string>>>({})
  const [formError, setFormError] = useState<string | null>(null)
  const [duplicates, setDuplicates] = useState<Customer[]>([])

  function set<K extends keyof typeof values>(key: K, value: (typeof values)[K]) {
    setValues((previous) => ({ ...previous, [key]: value }))
    setErrors((previous) => ({ ...previous, [key]: undefined }))
  }

  async function checkPhone() {
    const normalized = normalizePhone(values.phone)
    if (!normalized) {
      setDuplicates([])
      return
    }
    try {
      const found = await findCustomersByPhone(normalized)
      setDuplicates(found.filter((other) => other.id !== customer?.id))
    } catch {
      setDuplicates([])
    }
  }

  async function submit() {
    const next: Partial<Record<Field, string>> = {}
    if (values.name.trim().length < 2) next.name = t('customers.v_name')
    const phone = values.phone.trim() ? normalizePhone(values.phone) : ''
    if (phone === null) next.phone = t('shops.v_phone')
    const limit = values.credit_limit.trim() ? parseMoneyInput(values.credit_limit) : ''
    if (limit === null) next.credit_limit = t('customers.v_amount')
    setErrors(next)
    if (Object.keys(next).length) return
    setFormError(null)

    const input: CustomerInput = {
      name: values.name.trim(),
      phone: phone ?? '',
      address: values.address.trim(),
      region: values.region,
      telegram_username: values.telegram_username.trim(),
      latitude: location?.lat ?? null,
      longitude: location?.lng ?? null,
      ...(canEditPrivate
        ? {
            note: values.note.trim(),
            credit_limit: limit || null,
            ...(customer && hasDebt ? { debt_due_date: values.debt_due_date || null } : {}),
          }
        : {}),
    }
    try {
      const saved = customer
        ? await update.mutateAsync({ id: customer.id, input })
        : await create.mutateAsync(input)
      onSaved?.(saved)
      onClose()
    } catch (error) {
      const apiError = toApiError(error)
      const fieldErrors: Partial<Record<Field, string>> = {}
      for (const [field, messages] of Object.entries(apiError.fields)) {
        fieldErrors[field as Field] = messages.join(' ')
      }
      setErrors(fieldErrors)
      if (apiError.code !== 'validation_error') setFormError(errorMessage(apiError.code, apiError.message))
    }
  }

  return (
    <Modal
      open
      title={customer ? t('customers.edit_title') : t('customers.create_title')}
      onClose={onClose}
      size="lg"
      dismissible={!pending}
      footer={
        <>
          <Button variant="secondary" onClick={onClose} disabled={pending}>
            {t('common.cancel')}
          </Button>
          <Button type="submit" form="customer-form" loading={pending}>
            {t('common.save')}
          </Button>
        </>
      }
    >
      <form
        id="customer-form"
        className="flex flex-col gap-4"
        noValidate
        onSubmit={(event) => {
          event.preventDefault()
          void submit()
        }}
      >
        {formError && <Alert tone="error">{formError}</Alert>}
        <div className="grid gap-4 sm:grid-cols-2">
          <Input
            label={t('customers.name')}
            value={values.name}
            maxLength={200}
            onChange={(event) => set('name', event.target.value)}
            error={errors.name}
          />
          <div className="flex flex-col gap-1.5">
            <Input
              label={t('customers.phone')}
              placeholder={t('shops.field_phone_placeholder')}
              inputMode="tel"
              value={values.phone}
              onChange={(event) => set('phone', event.target.value)}
              onBlur={() => void checkPhone()}
              error={errors.phone}
            />
            {duplicates.length > 0 && (
              <p className="text-xs text-amber-600 dark:text-amber-400">
                {t('customers.phone_exists')}{' '}
                {duplicates.map((other, index) => (
                  <span key={other.id}>
                    {index > 0 && ', '}
                    <Link
                      to={`/shop/customers/${other.id}`}
                      className="underline"
                      target="_blank"
                      rel="noopener noreferrer"
                    >
                      {other.name}
                    </Link>
                  </span>
                ))}
              </p>
            )}
          </div>
          <Select
            label={t('shops.field_region')}
            placeholder={t('shops.field_region_none')}
            options={REGIONS.map((code) => ({ value: code, label: t(`regions.${code}`) }))}
            value={values.region}
            onChange={(event) => set('region', event.target.value as Region | '')}
          />
          <Input
            label={t('customers.telegram')}
            placeholder="@username"
            value={values.telegram_username}
            maxLength={64}
            onChange={(event) => set('telegram_username', event.target.value)}
          />
        </div>
        <Input
          label={t('customers.address')}
          value={values.address}
          maxLength={300}
          onChange={(event) => set('address', event.target.value)}
          error={errors.address}
        />
        {canEditPrivate && (
          <div className="grid gap-4 sm:grid-cols-2">
            <Input
              label={`${t('customers.credit_limit')} (${t('common.optional')})`}
              hint={t('customers.credit_limit_hint')}
              inputMode="decimal"
              placeholder={t('customers.credit_limit_none')}
              value={values.credit_limit}
              onChange={(event) => set('credit_limit', event.target.value)}
              error={errors.credit_limit}
            />
            {customer && hasDebt && (
              <Input
                type="date"
                label={t('customers.debt_due_date')}
                hint={t('customers.debt_due_date_hint')}
                value={values.debt_due_date}
                onChange={(event) => set('debt_due_date', event.target.value)}
                error={errors.debt_due_date}
              />
            )}
          </div>
        )}
        {canEditPrivate && (
          <Input
            label={`${t('customers.note')} (${t('common.optional')})`}
            hint={t('customers.note_hint')}
            value={values.note}
            maxLength={500}
            onChange={(event) => set('note', event.target.value)}
          />
        )}
        <fieldset className="flex flex-col gap-2">
          <legend className="mb-2 text-sm font-semibold">{t('customers.location')}</legend>
          <LocationPicker
            value={location}
            onChange={setLocation}
            error={errors.latitude ?? errors.longitude}
          />
        </fieldset>
      </form>
    </Modal>
  )
}

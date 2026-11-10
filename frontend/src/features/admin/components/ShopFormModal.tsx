import { zodResolver } from '@hookform/resolvers/zod'
import { useState } from 'react'
import { useForm, useWatch, type FieldValues, type Path, type UseFormSetError } from 'react-hook-form'
import { useTranslation } from 'react-i18next'

import { applyFieldErrors, toApiError } from '@/shared/api/errors'
import { errorMessage } from '@/shared/i18n'
import { Alert } from '@/shared/ui/Alert'
import { Button } from '@/shared/ui/Button'
import { Input } from '@/shared/ui/Input'
import { LocationPicker } from '@/shared/ui/LocationPicker'
import { Modal } from '@/shared/ui/Modal'
import { Select } from '@/shared/ui/Select'

import { useCreateShop, useUpdateShop } from '../hooks'
import {
  shopCreateSchema,
  shopEditSchema,
  slugify,
  toShopCreateInput,
  toShopFields,
  type ShopCreateForm,
  type ShopEditForm,
} from '../shopSchema'
import { REGIONS, type Shop } from '../types'
import { TempPasswordView } from './TempPasswordView'

const CREATE_FIELDS = [
  'name',
  'slug',
  'username',
  'full_name',
  'phone',
  'region',
  'address',
  'latitude',
  'longitude',
] as const
const EDIT_FIELDS = ['name', 'phone', 'region', 'address', 'latitude', 'longitude'] as const

function useRegionOptions() {
  const { t } = useTranslation()
  return REGIONS.map((code) => ({ value: code, label: t(`regions.${code}`) }))
}

function handleError<T extends FieldValues>(
  error: unknown,
  setError: UseFormSetError<T>,
  fields: readonly Path<T>[],
  setFormError: (message: string | null) => void,
) {
  const apiError = toApiError(error)
  const unmatched = applyFieldErrors(apiError, setError, fields)
  if (apiError.code !== 'validation_error' || unmatched.length) {
    setFormError(unmatched[0] ?? errorMessage(apiError.code, apiError.message))
  }
}

/* ------------------------------------------------------------------ create */

export function CreateShopModal({ open, onClose }: { open: boolean; onClose: () => void }) {
  const { t } = useTranslation()
  const regionOptions = useRegionOptions()
  const mutation = useCreateShop()
  const [formError, setFormError] = useState<string | null>(null)
  // One-time credentials: local state only, cleared on close.
  const [credentials, setCredentials] = useState<{
    username: string
    password: string
    shopName: string
  } | null>(null)

  const {
    register,
    handleSubmit,
    setError,
    setValue,
    getFieldState,
    reset,
    control,
    formState: { errors },
  } = useForm<ShopCreateForm>({
    resolver: zodResolver(shopCreateSchema()),
    defaultValues: {
      name: '',
      slug: '',
      username: '',
      full_name: '',
      phone: '',
      region: '',
      address: '',
      latitude: '',
      longitude: '',
    },
  })

  function close() {
    setCredentials(null)
    setFormError(null)
    mutation.reset()
    reset()
    onClose()
  }

  const onSubmit = handleSubmit(async (values) => {
    setFormError(null)
    try {
      const result = await mutation.mutateAsync(toShopCreateInput(values))
      setCredentials({
        username: result.shop.admin?.username ?? values.username,
        password: result.temp_password,
        shopName: result.shop.name,
      })
      mutation.reset() // drop the password from the mutation state right away
    } catch (error) {
      handleError(error, setError, CREATE_FIELDS, setFormError)
    }
  })

  const nameField = register('name')
  const [latitude, longitude] = useWatch({ control, name: ['latitude', 'longitude'] })

  return (
    <Modal
      open={open}
      title={credentials ? t('shops.temp_title') : t('shops.form_create_title')}
      onClose={close}
      size="lg"
      dismissible={!mutation.isPending}
      footer={
        credentials ? (
          <Button onClick={close}>{t('shops.temp_done')}</Button>
        ) : (
          <>
            <Button variant="secondary" onClick={close} disabled={mutation.isPending}>
              {t('common.cancel')}
            </Button>
            <Button type="submit" form="create-shop-form" loading={mutation.isPending}>
              {t('shops.create_submit')}
            </Button>
          </>
        )
      }
    >
      {credentials ? (
        <TempPasswordView
          intro={t('shops.temp_created')}
          username={credentials.username}
          password={credentials.password}
          shopName={credentials.shopName}
        />
      ) : (
        <form
          id="create-shop-form"
          className="flex flex-col gap-4"
          onSubmit={(event) => void onSubmit(event)}
          noValidate
        >
          {formError && <Alert tone="error">{formError}</Alert>}
          <div className="grid gap-4 sm:grid-cols-2">
            <Input
              label={t('shops.field_name')}
              error={errors.name?.message}
              {...nameField}
              onChange={(event) => {
                void nameField.onChange(event)
                if (!getFieldState('slug').isDirty) {
                  setValue('slug', slugify(event.target.value))
                }
              }}
            />
            <Input
              label={t('shops.field_slug')}
              hint={t('shops.field_slug_hint')}
              autoCapitalize="none"
              spellCheck={false}
              error={errors.slug?.message}
              {...register('slug')}
            />
            <Input
              label={t('shops.field_phone')}
              placeholder={t('shops.field_phone_placeholder')}
              inputMode="tel"
              error={errors.phone?.message}
              {...register('phone')}
            />
            <Select
              label={t('shops.field_region')}
              placeholder={t('shops.field_region_none')}
              options={regionOptions}
              error={errors.region?.message}
              {...register('region')}
            />
          </div>
          <Input label={t('shops.field_address')} error={errors.address?.message} {...register('address')} />

          <fieldset className="flex flex-col gap-2">
            <legend className="mb-2 text-sm font-semibold">{t('shops.section_location')}</legend>
            <LocationPicker
              value={latitude && longitude ? { lat: latitude, lng: longitude } : null}
              onChange={(next) => {
                setValue('latitude', next?.lat ?? '', { shouldDirty: true, shouldValidate: true })
                setValue('longitude', next?.lng ?? '', { shouldDirty: true, shouldValidate: true })
              }}
              error={errors.latitude?.message ?? errors.longitude?.message}
            />
          </fieldset>

          <fieldset className="grid gap-4 sm:grid-cols-2">
            <legend className="mb-2 text-sm font-semibold">{t('shops.section_admin')}</legend>
            <Input
              label={t('shops.field_username')}
              autoCapitalize="none"
              autoComplete="off"
              spellCheck={false}
              error={errors.username?.message}
              {...register('username')}
            />
            <Input
              label={t('shops.field_full_name')}
              error={errors.full_name?.message}
              {...register('full_name')}
            />
          </fieldset>
        </form>
      )}
    </Modal>
  )
}

/* -------------------------------------------------------------------- edit */

export function EditShopModal({ shop, onClose }: { shop: Shop | null; onClose: () => void }) {
  return shop ? <EditShopForm key={shop.id} shop={shop} onClose={onClose} /> : null
}

function EditShopForm({ shop, onClose }: { shop: Shop; onClose: () => void }) {
  const { t } = useTranslation()
  const regionOptions = useRegionOptions()
  const mutation = useUpdateShop()
  const [formError, setFormError] = useState<string | null>(null)

  const {
    register,
    handleSubmit,
    setError,
    setValue,
    control,
    formState: { errors },
  } = useForm<ShopEditForm>({
    resolver: zodResolver(shopEditSchema()),
    defaultValues: {
      name: shop.name,
      phone: shop.phone,
      region: shop.region,
      address: shop.address,
      latitude: shop.latitude ?? '',
      longitude: shop.longitude ?? '',
    },
  })

  const [latitude, longitude] = useWatch({ control, name: ['latitude', 'longitude'] })

  const onSubmit = handleSubmit(async (values) => {
    setFormError(null)
    try {
      await mutation.mutateAsync({ id: shop.id, input: toShopFields(values) })
      onClose()
    } catch (error) {
      handleError(error, setError, EDIT_FIELDS, setFormError)
    }
  })

  return (
    <Modal
      open
      title={t('shops.form_edit_title')}
      onClose={onClose}
      size="lg"
      dismissible={!mutation.isPending}
      footer={
        <>
          <Button variant="secondary" onClick={onClose} disabled={mutation.isPending}>
            {t('common.cancel')}
          </Button>
          <Button type="submit" form="edit-shop-form" loading={mutation.isPending}>
            {t('shops.edit_submit')}
          </Button>
        </>
      }
    >
      <form
        id="edit-shop-form"
        className="flex flex-col gap-4"
        onSubmit={(event) => void onSubmit(event)}
        noValidate
      >
        {formError && <Alert tone="error">{formError}</Alert>}
        <div className="grid gap-4 sm:grid-cols-2">
          <Input label={t('shops.field_name')} error={errors.name?.message} {...register('name')} />
          <Input
            label={t('shops.field_slug')}
            value={shop.slug}
            readOnly
            disabled
            hint={t('shops.field_slug_readonly')}
          />
          <Input
            label={t('shops.field_phone')}
            placeholder={t('shops.field_phone_placeholder')}
            inputMode="tel"
            error={errors.phone?.message}
            {...register('phone')}
          />
          <Select
            label={t('shops.field_region')}
            placeholder={t('shops.field_region_none')}
            options={regionOptions}
            error={errors.region?.message}
            {...register('region')}
          />
        </div>
        <Input label={t('shops.field_address')} error={errors.address?.message} {...register('address')} />
        <fieldset className="flex flex-col gap-2">
          <legend className="mb-2 text-sm font-semibold">{t('shops.section_location')}</legend>
          <LocationPicker
            value={latitude && longitude ? { lat: latitude, lng: longitude } : null}
            onChange={(next) => {
              setValue('latitude', next?.lat ?? '', { shouldDirty: true, shouldValidate: true })
              setValue('longitude', next?.lng ?? '', { shouldDirty: true, shouldValidate: true })
            }}
            error={errors.latitude?.message ?? errors.longitude?.message}
          />
        </fieldset>
      </form>
    </Modal>
  )
}

import { useMutation, useQuery, useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'
import { useTranslation } from 'react-i18next'

import { REGIONS } from '@/features/admin/types'
import { ChangePasswordForm } from '@/features/auth/components/ChangePasswordForm'
import { useAuthStore } from '@/features/auth/store'
import { AdminBotPanel } from '@/features/telegram/components/AdminBotPanel'
import { TelegramLinkPanel } from '@/features/telegram/components/TelegramLinkPanel'
import { toApiError } from '@/shared/api/errors'
import { errorMessage } from '@/shared/i18n'
import { applyLanguage, LANGUAGE_LABELS, LANGUAGES, type Language } from '@/shared/i18n/language'
import { Alert } from '@/shared/ui/Alert'
import { Button } from '@/shared/ui/Button'
import { Input } from '@/shared/ui/Input'
import { LocationPicker } from '@/shared/ui/LocationPicker'
import { PageHeader, Panel } from '@/shared/ui/PageHeader'
import { Select } from '@/shared/ui/Select'
import { Skeleton } from '@/shared/ui/Skeleton'
import { normalizePhone } from '@/shared/utils/phone'

import { CreditTermsPanel } from '../components/CreditTermsPanel'
import { DailyReportPanel } from '../components/DailyReportPanel'
import { SubscriptionPanel } from '../components/SubscriptionPanel'
import { getShopSettings, updateProfile, updateShopSettings, type ShopSettings } from '../api'

type Notice = { tone: 'success' | 'error'; text: string } | null

function firstError(error: unknown): string {
  const apiError = toApiError(error)
  return Object.values(apiError.fields).flat()[0] ?? errorMessage(apiError.code, apiError.message)
}

function ProfileSection() {
  const { t } = useTranslation()
  const user = useAuthStore((state) => state.user)
  const [fullName, setFullName] = useState(user?.full_name ?? '')
  const [language, setLanguage] = useState<Language>(user?.language ?? 'uz')
  const [notice, setNotice] = useState<Notice>(null)
  const mutation = useMutation({
    mutationFn: updateProfile,
    onSuccess: async (updated) => {
      useAuthStore.getState().setUser(updated)
      await applyLanguage(updated.language)
      setNotice({ tone: 'success', text: t('settings.saved') })
    },
    onError: (error) => setNotice({ tone: 'error', text: firstError(error) }),
  })

  return (
    <Panel title={t('settings.profile_title')} subtitle={t('settings.profile_subtitle')}>
      <form
        className="flex flex-col gap-4 px-5 pb-5"
        onSubmit={(event) => {
          event.preventDefault()
          setNotice(null)
          mutation.mutate({ full_name: fullName, language })
        }}
      >
        {notice && <Alert tone={notice.tone}>{notice.text}</Alert>}
        <div className="grid gap-4 sm:grid-cols-2">
          <Input label={t('auth.username')} value={user?.username ?? ''} readOnly disabled />
          <Input
            label={t('settings.full_name')}
            value={fullName}
            maxLength={150}
            onChange={(event) => setFullName(event.target.value)}
          />
          <Select
            label={t('settings.language')}
            options={LANGUAGES.map((value) => ({ value, label: LANGUAGE_LABELS[value] }))}
            value={language}
            onChange={(event) => setLanguage(event.target.value as Language)}
          />
        </div>
        <Button type="submit" loading={mutation.isPending} className="self-start">
          {t('settings.save')}
        </Button>
      </form>
    </Panel>
  )
}

function SecuritySection() {
  const { t } = useTranslation()
  const [done, setDone] = useState(false)
  const [formKey, setFormKey] = useState(0)
  return (
    <Panel title={t('settings.security_title')} subtitle={t('settings.security_subtitle')}>
      <div className="flex flex-col gap-4 px-5 pb-5">
        {done && <Alert tone="success">{t('settings.password_changed')}</Alert>}
        <ChangePasswordForm
          key={formKey}
          onDone={() => {
            setDone(true)
            setFormKey((value) => value + 1)
          }}
        />
      </div>
    </Panel>
  )
}

function ShopForm({ shop, readOnly }: { shop: ShopSettings; readOnly: boolean }) {
  const { t } = useTranslation()
  const queryClient = useQueryClient()
  const [phone, setPhone] = useState(shop.phone)
  const [region, setRegion] = useState(shop.region)
  const [address, setAddress] = useState(shop.address)
  const [location, setLocation] = useState(
    shop.latitude && shop.longitude ? { lat: shop.latitude, lng: shop.longitude } : null,
  )
  const [notice, setNotice] = useState<Notice>(null)
  const [phoneError, setPhoneError] = useState<string | null>(null)
  const mutation = useMutation({
    mutationFn: updateShopSettings,
    onSuccess: (updated) => {
      queryClient.setQueryData(['shop', 'settings'], updated)
      setNotice({ tone: 'success', text: t('settings.saved') })
    },
    onError: (error) => setNotice({ tone: 'error', text: firstError(error) }),
  })

  function save() {
    setNotice(null)
    const normalized = phone.trim() ? normalizePhone(phone) : ''
    if (normalized === null) {
      setPhoneError(t('shops.v_phone'))
      return
    }
    setPhoneError(null)
    mutation.mutate({
      phone: normalized,
      region,
      address: address.trim(),
      latitude: location?.lat ?? null,
      longitude: location?.lng ?? null,
    })
  }

  return (
    <form
      className="flex flex-col gap-4 px-5 pb-5"
      onSubmit={(event) => {
        event.preventDefault()
        save()
      }}
    >
      {notice && <Alert tone={notice.tone}>{notice.text}</Alert>}
      <div className="grid gap-4 sm:grid-cols-2">
        <Input
          label={t('settings.shop_name')}
          value={shop.name}
          readOnly
          disabled
          hint={t('settings.shop_name_hint')}
        />
        <Input
          label={t('shops.field_phone')}
          placeholder={t('shops.field_phone_placeholder')}
          inputMode="tel"
          value={phone}
          onChange={(event) => setPhone(event.target.value)}
          error={phoneError ?? undefined}
          disabled={readOnly}
        />
        <Select
          label={t('shops.field_region')}
          placeholder={t('shops.field_region_none')}
          options={REGIONS.map((code) => ({ value: code, label: t(`regions.${code}`) }))}
          value={region}
          onChange={(event) => setRegion(event.target.value as ShopSettings['region'])}
          disabled={readOnly}
        />
        <Input
          label={t('shops.field_address')}
          value={address}
          maxLength={300}
          onChange={(event) => setAddress(event.target.value)}
          disabled={readOnly}
        />
      </div>
      {!readOnly && <LocationPicker value={location} onChange={setLocation} />}
      {!readOnly && (
        <Button type="submit" loading={mutation.isPending} className="self-start">
          {t('settings.save')}
        </Button>
      )}
    </form>
  )
}

function ShopSection() {
  const { t } = useTranslation()
  const readOnly = useAuthStore((state) => Boolean(state.user?.subscription_read_only))
  const shop = useQuery({ queryKey: ['shop', 'settings'], queryFn: getShopSettings })
  return (
    <Panel title={t('settings.shop_title')} subtitle={t('settings.shop_subtitle')}>
      {shop.isPending ? (
        <div className="px-5 pb-5">
          <Skeleton className="h-40" />
        </div>
      ) : shop.isError ? (
        <div className="px-5 pb-5">
          <Alert tone="error">{t('common.load_error')}</Alert>
        </div>
      ) : (
        <ShopForm shop={shop.data} readOnly={readOnly} />
      )}
    </Panel>
  )
}

export default function SettingsPage() {
  const { t } = useTranslation()
  const role = useAuthStore((state) => state.user?.role)
  const isShopAdmin = role === 'SHOP_ADMIN'
  const canLinkTelegram =
    role === 'SUPER_ADMIN' || role === 'SHOP_ADMIN' || role === 'AGENT' || role === 'DRIVER'
  return (
    <div className="flex flex-col gap-6">
      <PageHeader title={t('settings.title')} subtitle={t('settings.subtitle')} />
      <div className="grid gap-4 xl:grid-cols-2">
        <ProfileSection />
        <SecuritySection />
      </div>
      {canLinkTelegram && <TelegramLinkPanel />}
      {role === 'SUPER_ADMIN' && <AdminBotPanel />}
      {isShopAdmin && <SubscriptionPanel />}
      {isShopAdmin && <ShopSection />}
      {isShopAdmin && <DailyReportPanel />}
      {isShopAdmin && <CreditTermsPanel />}
    </div>
  )
}

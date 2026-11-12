import { useMutation, useQueryClient } from '@tanstack/react-query'
import { useState } from 'react'
import { useTranslation } from 'react-i18next'

import { toApiError } from '@/shared/api/errors'
import { useIdempotencyKey } from '@/shared/hooks/useIdempotencyKey'
import { errorMessage } from '@/shared/i18n'
import { Alert } from '@/shared/ui/Alert'
import { Input } from '@/shared/ui/Input'
import { LocationPicker } from '@/shared/ui/LocationPicker'
import type { LatLng } from '@/shared/utils/geo'

import { createOrder, type TmaSession } from '../api'
import { BottomAction } from '../bridge'
import { useCart } from '../cart'
import { useNav } from '../nav'
import { haptic } from '../telegram'

/** Last step: where to deliver. The location is required (the driver navigates to it). */
export function CheckoutPage({ session }: { session: TmaSession }) {
  const { t } = useTranslation()
  const queryClient = useQueryClient()
  const items = useCart((state) => state.items)
  const clearCart = useCart((state) => state.clear)
  const { comment, setComment, open } = useNav()
  const { customer } = session
  const [location, setLocation] = useState<LatLng | null>(
    customer.latitude && customer.longitude ? { lat: customer.latitude, lng: customer.longitude } : null,
  )
  const [address, setAddress] = useState(customer.address)
  const [error, setError] = useState<string | null>(null)
  const [idempotencyKey, renewKey] = useIdempotencyKey()

  const mutation = useMutation({
    mutationFn: () =>
      createOrder(
        {
          items: Object.values(items).map((item) => ({
            product_id: item.product.id,
            quantity: item.quantity,
          })),
          latitude: Number(location?.lat).toFixed(6),
          longitude: Number(location?.lng).toFixed(6),
          address: address.trim(),
          comment: comment.trim(),
        },
        idempotencyKey,
      ),
    onMutate: () => setError(null),
    onSuccess: async (order) => {
      haptic('success')
      renewKey()
      clearCart()
      setComment('')
      await queryClient.invalidateQueries({ queryKey: ['tma'] })
      open({ name: 'order', id: order.id, justPlaced: true })
    },
    onError: (err) => {
      haptic('error')
      const apiError = toApiError(err)
      setError(Object.values(apiError.fields).flat()[0] ?? errorMessage(apiError.code, apiError.message))
    },
  })

  return (
    <div className="flex flex-col gap-4">
      <h1 className="text-lg font-semibold">{t('tma.checkout_title')}</h1>
      {error && <Alert tone="error">{error}</Alert>}
      <section className="flex flex-col gap-2">
        <p className="text-sm font-medium">{t('tma.where')}</p>
        <p className="text-xs text-muted">{t('tma.where_hint')}</p>
        <LocationPicker value={location} onChange={setLocation} />
      </section>
      <Input
        label={t('tma.address')}
        placeholder={t('tma.address_placeholder')}
        maxLength={300}
        value={address}
        onChange={(event) => setAddress(event.target.value)}
      />
      {!location && <Alert tone="warning">{t('tma.need_location')}</Alert>}
      <BottomAction
        text={t('tma.place_order')}
        disabled={!location || mutation.isPending}
        loading={mutation.isPending}
        onClick={() => location && !mutation.isPending && mutation.mutate()}
      />
    </div>
  )
}

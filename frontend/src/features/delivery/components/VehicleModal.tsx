import { useState } from 'react'
import { useTranslation } from 'react-i18next'

import { useAgents } from '@/features/agents/hooks'
import { toApiError } from '@/shared/api/errors'
import { errorMessage } from '@/shared/i18n'
import { Alert } from '@/shared/ui/Alert'
import { Button } from '@/shared/ui/Button'
import { Input } from '@/shared/ui/Input'
import { Modal } from '@/shared/ui/Modal'
import { Select } from '@/shared/ui/Select'

import { useSaveVehicle } from '../hooks'
import { VEHICLE_KINDS, type Vehicle, type VehicleKind } from '../types'

export function VehicleModal({
  open,
  vehicle,
  onClose,
}: {
  open: boolean
  vehicle: Vehicle | null
  onClose: () => void
}) {
  return open ? <VehicleForm key={vehicle?.id ?? 'new'} vehicle={vehicle} onClose={onClose} /> : null
}

function VehicleForm({ vehicle, onClose }: { vehicle: Vehicle | null; onClose: () => void }) {
  const { t } = useTranslation()
  const save = useSaveVehicle()
  const drivers = useAgents({ page: 1, page_size: 100 }, 'drivers')
  const [plate, setPlate] = useState(vehicle?.plate_display ?? '')
  const [name, setName] = useState(vehicle?.name ?? '')
  const [kind, setKind] = useState<VehicleKind>(vehicle?.kind ?? 'van')
  const [capacity, setCapacity] = useState(vehicle?.capacity_kg?.replace(/\.0$/, '') ?? '')
  const [driverId, setDriverId] = useState(vehicle?.default_driver?.id ?? '')
  const [note, setNote] = useState(vehicle?.note ?? '')
  const [errors, setErrors] = useState<Record<string, string>>({})
  const [formError, setFormError] = useState<string | null>(null)

  async function submit() {
    const capacityValue = capacity.trim().replace(',', '.')
    if (capacityValue && !/^\d+(\.\d)?$/.test(capacityValue)) {
      setErrors({ capacity_kg: t('delivery.v_capacity') })
      return
    }
    setErrors({})
    setFormError(null)
    try {
      await save.mutateAsync({
        id: vehicle?.id ?? null,
        input: {
          plate_number: plate,
          name: name.trim(),
          kind,
          capacity_kg: capacityValue || null,
          default_driver_id: driverId || null,
          note: note.trim(),
        },
      })
      onClose()
    } catch (error) {
      const apiError = toApiError(error)
      const fields = Object.fromEntries(Object.entries(apiError.fields).map(([k, v]) => [k, v.join(' ')]))
      setErrors(fields)
      if (Object.keys(fields).length === 0) setFormError(errorMessage(apiError.code, apiError.message))
    }
  }

  return (
    <Modal
      open
      title={vehicle ? t('delivery.vehicle_edit') : t('delivery.vehicle_new')}
      onClose={onClose}
      dismissible={!save.isPending}
      footer={
        <>
          <Button variant="secondary" onClick={onClose} disabled={save.isPending}>
            {t('common.cancel')}
          </Button>
          <Button type="submit" form="vehicle-form" loading={save.isPending}>
            {t('common.save')}
          </Button>
        </>
      }
    >
      <form
        id="vehicle-form"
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
            label={t('delivery.plate')}
            placeholder="01 A 123 BC"
            value={plate}
            autoCapitalize="characters"
            hint={t('delivery.plate_hint')}
            error={errors.plate_number}
            onChange={(event) => setPlate(event.target.value)}
          />
          <Input
            label={t('delivery.vehicle_name')}
            placeholder="Damas, Isuzu NPR"
            value={name}
            maxLength={100}
            error={errors.name}
            onChange={(event) => setName(event.target.value)}
          />
          <Select
            label={t('delivery.kind')}
            options={VEHICLE_KINDS.map((value) => ({ value, label: t(`delivery.kind_${value}`) }))}
            value={kind}
            onChange={(event) => setKind(event.target.value as VehicleKind)}
          />
          <Input
            label={t('delivery.capacity')}
            inputMode="decimal"
            placeholder="1000"
            value={capacity}
            error={errors.capacity_kg}
            onChange={(event) => setCapacity(event.target.value)}
          />
          <Select
            label={t('delivery.default_driver')}
            placeholder={t('delivery.no_driver')}
            options={(drivers.data?.results ?? [])
              .filter((driver) => driver.is_active)
              .map((driver) => ({ value: driver.id, label: driver.full_name || driver.username }))}
            value={driverId}
            onChange={(event) => setDriverId(event.target.value)}
          />
          <Input
            label={t('delivery.note')}
            value={note}
            maxLength={300}
            onChange={(event) => setNote(event.target.value)}
          />
        </div>
      </form>
    </Modal>
  )
}

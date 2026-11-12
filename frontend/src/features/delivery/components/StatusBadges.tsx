import { useTranslation } from 'react-i18next'

import { Badge } from '@/shared/ui/Badge'

import type { StopStatus, TripStatus } from '../types'

const TRIP_TONE = {
  planned: 'info',
  in_progress: 'warning',
  completed: 'success',
  cancelled: 'neutral',
} as const
const STOP_TONE = {
  pending: 'neutral',
  arrived: 'info',
  delivered: 'success',
  failed: 'danger',
  skipped: 'neutral',
} as const

export function TripStatusBadge({ status }: { status: TripStatus }) {
  const { t } = useTranslation()
  return (
    <Badge tone={TRIP_TONE[status]} dot>
      {t(`delivery.trip_${status}`)}
    </Badge>
  )
}

export function StopStatusBadge({ status }: { status: StopStatus }) {
  const { t } = useTranslation()
  return (
    <Badge tone={STOP_TONE[status]} dot>
      {t(`delivery.stop_${status}`)}
    </Badge>
  )
}

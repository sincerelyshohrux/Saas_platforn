import { useTranslation } from 'react-i18next'

import { Badge } from '@/shared/ui/Badge'

import type { OrderStatus } from '../types'

const TONE: Record<OrderStatus, 'info' | 'warning' | 'success' | 'neutral' | 'danger'> = {
  new: 'info',
  confirmed: 'warning',
  in_delivery: 'warning',
  delivered: 'success',
  cancelled: 'neutral',
}

export function OrderStatusBadge({ status }: { status: OrderStatus }) {
  const { t } = useTranslation()
  return (
    <Badge tone={TONE[status]} dot>
      {t(`orders.status_${status}`)}
    </Badge>
  )
}

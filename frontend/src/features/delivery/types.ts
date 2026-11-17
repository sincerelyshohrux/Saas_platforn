import type { IsoDateTime, Money, Quantity, Uuid } from '@/shared/api/types'
import type { Unit } from '@/shared/utils/quantity'

export type VehicleKind = 'car' | 'van' | 'truck' | 'trailer' | 'motorcycle'
export const VEHICLE_KINDS: readonly VehicleKind[] = ['van', 'truck', 'car', 'trailer', 'motorcycle']
export type TripStatus = 'planned' | 'in_progress' | 'completed' | 'cancelled'
export type StopStatus = 'pending' | 'arrived' | 'delivered' | 'failed' | 'skipped'
export type FailureReason = 'absent' | 'refused' | 'closed' | 'wrong_address' | 'other'
export const FAILURE_REASONS: readonly FailureReason[] = [
  'absent',
  'refused',
  'closed',
  'wrong_address',
  'other',
]

export type CourierRole = 'DRIVER' | 'AGENT' | 'SHOP_ADMIN'

export interface Person {
  id: Uuid
  name: string
  role: CourierRole
}

export interface Vehicle {
  id: Uuid
  plate_number: string
  plate_display: string
  name: string
  kind: VehicleKind
  capacity_kg: string | null
  default_driver: Person | null
  note: string
  is_active: boolean
  created_at: IsoDateTime
}

export interface VehicleInput {
  plate_number: string
  name: string
  kind: VehicleKind
  capacity_kg: string | null
  default_driver_id: Uuid | null
  note: string
}

export interface QueueOrder {
  order_id: Uuid
  number: number
  customer_id: Uuid
  customer_name: string
  phone: string
  address: string
  region: string
  latitude: string | null
  longitude: string | null
  has_location: boolean
  total: Money
  debt_amount: Money
  weight_kg: Quantity
  created_at: IsoDateTime
}

export interface Stop {
  id: Uuid
  sequence: number
  status: StopStatus
  is_active: boolean
  order_id: Uuid
  order_number: number
  order_total: Money
  amount_to_collect: Money
  customer_id: Uuid
  customer_name: string
  customer_phone: string
  address: string
  latitude: string | null
  longitude: string | null
  weight_kg: Quantity
  collected_amount: Money
  failure_reason: FailureReason | ''
  note: string
  arrived_at: IsoDateTime | null
  completed_at: IsoDateTime | null
}

export interface Trip {
  id: Uuid
  number: number
  date: string
  status: TripStatus
  /** null = an agent or the shop admin delivers with their own transport. */
  vehicle: Vehicle | null
  /** The courier: a driver, an agent or the shop admin. */
  driver: Person
  planned_weight_kg: Quantity
  note: string
  started_at: IsoDateTime | null
  finished_at: IsoDateTime | null
  stops_total: number
  stops_delivered: number
  stops_failed: number
  delivered_kg: Quantity
  collected: Money
  cash_handed: {
    expected_amount: Money
    handed_amount: Money
    difference: Money
    created_at: IsoDateTime
  } | null
  created_at: IsoDateTime
}

export interface TripDetail extends Trip {
  stops: Stop[]
}

export interface TripInput {
  date: string
  vehicle_id: Uuid | null
  driver_id: Uuid
  order_ids: Uuid[]
  note: string
}

export interface LiveData {
  trips: Trip[]
  vehicles: Array<{
    trip_id: Uuid
    vehicle_name: string
    plate_number: string
    driver_name: string
    latitude: string
    longitude: string
    recorded_at: IsoDateTime
    online: boolean
  }>
  stops: Array<{
    id: Uuid
    trip_id: Uuid
    sequence: number
    status: StopStatus
    customer_name: string
    order_number: number
    latitude: string | null
    longitude: string | null
  }>
}

export interface TrackPoint {
  latitude: string
  longitude: string
  accuracy: number
  recorded_at: IsoDateTime
}

// ---------------------------------------------------------------------------------------------- driver

export interface DriverTrip {
  id: Uuid
  number: number
  date: string
  status: TripStatus
  vehicle_name: string
  plate_number: string
  note: string
  started_at: IsoDateTime | null
  finished_at: IsoDateTime | null
  stops_total: number
  stops_delivered: number
}

export interface DriverStop {
  id: Uuid
  sequence: number
  status: StopStatus
  order_number: number
  /** null once the trip is closed (privacy). */
  customer: {
    name: string
    phone: string
    address: string
    latitude: string | null
    longitude: string | null
    balance: Money
  } | null
  items: Array<{ product_name: string; unit: Unit; quantity: Quantity; is_bonus: boolean }>
  amount_to_collect: Money
  collected_amount: Money
  failure_reason: FailureReason | ''
  arrived_at: IsoDateTime | null
  completed_at: IsoDateTime | null
}

export interface DriverTripDetail extends DriverTrip {
  stops: DriverStop[]
}

// ---------------------------------------------------------------------------------------------- report

export interface ReportCourier {
  id: Uuid
  name: string
  role: CourierRole
  trips: number
  stops_delivered: number
  stops_failed: number
  delivered_total: Money
  collected: Money
  delivered_kg: Quantity
}

export interface ReportProduct {
  courier_id: Uuid
  product_id: Uuid
  product_code: string
  product_name: string
  unit: Unit
  quantity: Quantity
  amount: Money
  orders: number
}

export interface ReportDelivery {
  id: Uuid
  trip_number: number
  order_id: Uuid
  order_number: number
  order_total: Money
  customer_name: string
  completed_at: IsoDateTime | null
  collected_amount: Money
}

export interface DeliveryReport {
  date_from: string
  date_to: string
  couriers: ReportCourier[]
  products: ReportProduct[]
  deliveries: ReportDelivery[]
}

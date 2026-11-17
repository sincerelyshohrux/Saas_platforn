import { cleanParams } from '@/features/admin/api'
import { api } from '@/shared/api/client'
import type { Uuid } from '@/shared/api/types'

import type {
  DeliveryReport,
  DriverStop,
  DriverTrip,
  DriverTripDetail,
  FailureReason,
  LiveData,
  QueueOrder,
  TrackPoint,
  Trip,
  TripDetail,
  TripInput,
  Vehicle,
  VehicleInput,
} from './types'

export async function listVehicles(): Promise<Vehicle[]> {
  const { data } = await api.get<Vehicle[]>('/vehicles/')
  return data
}

export async function saveVehicle(
  id: Uuid | null,
  input: Partial<VehicleInput> & { is_active?: boolean },
): Promise<Vehicle> {
  const { data } = id
    ? await api.patch<Vehicle>(`/vehicles/${id}/`, input)
    : await api.post<Vehicle>('/vehicles/', input)
  return data
}

export async function getQueue(region?: string): Promise<QueueOrder[]> {
  const { data } = await api.get<QueueOrder[]>('/delivery/queue/', { params: cleanParams({ region }) })
  return data
}

export async function listTrips(params: {
  date?: string
  status?: string
}): Promise<{ results: Trip[]; count: number }> {
  const { data } = await api.get<{ results: Trip[]; count: number }>('/delivery/trips/', {
    params: cleanParams({ ...params, page_size: 100 }),
  })
  return data
}

export async function getTrip(id: Uuid): Promise<TripDetail> {
  const { data } = await api.get<TripDetail>(`/delivery/trips/${id}/`)
  return data
}

export async function createTrip(input: TripInput): Promise<TripDetail> {
  const { data } = await api.post<TripDetail>('/delivery/trips/', input)
  return data
}

export async function updateTrip(id: Uuid, input: Partial<TripInput>): Promise<TripDetail> {
  const { data } = await api.patch<TripDetail>(`/delivery/trips/${id}/`, input)
  return data
}

export async function tripAction(id: Uuid, action: 'auto-order' | 'cancel'): Promise<TripDetail> {
  const { data } = await api.post<TripDetail>(`/delivery/trips/${id}/${action}/`)
  return data
}

export async function reorderTrip(id: Uuid, stopIds: Uuid[]): Promise<TripDetail> {
  const { data } = await api.post<TripDetail>(`/delivery/trips/${id}/reorder/`, { stop_ids: stopIds })
  return data
}

export async function cashHandover(id: Uuid, input: { handed_amount: string; note: string }): Promise<void> {
  await api.post(`/delivery/trips/${id}/cash-handover/`, input)
}

export async function getLive(date: string): Promise<LiveData> {
  const { data } = await api.get<LiveData>('/delivery/live/', { params: { date } })
  return data
}

export async function getTrack(id: Uuid): Promise<TrackPoint[]> {
  const { data } = await api.get<TrackPoint[]>(`/delivery/trips/${id}/track/`)
  return data
}

// ---------------------------------------------------------------------------------------------- driver

export async function driverTrips(date: string): Promise<DriverTrip[]> {
  const { data } = await api.get<DriverTrip[]>('/driver/trips/', { params: { date } })
  return data
}

export async function driverTrip(id: Uuid): Promise<DriverTripDetail> {
  const { data } = await api.get<DriverTripDetail>(`/driver/trips/${id}/`)
  return data
}

export async function startTrip(id: Uuid): Promise<DriverTripDetail> {
  const { data } = await api.post<DriverTripDetail>(`/driver/trips/${id}/start/`)
  return data
}

export async function arriveStop(id: Uuid): Promise<DriverStop> {
  const { data } = await api.post<DriverStop>(`/driver/stops/${id}/arrive/`)
  return data
}

export async function deliverStop(
  id: Uuid,
  input: { collected_amount: string; latitude?: string; longitude?: string; accuracy?: number },
  idempotencyKey: string,
): Promise<DriverStop> {
  const { data } = await api.post<DriverStop>(`/driver/stops/${id}/deliver/`, input, {
    headers: { 'Idempotency-Key': idempotencyKey },
  })
  return data
}

export async function failStop(
  id: Uuid,
  input: { reason: FailureReason; note: string },
): Promise<DriverStop> {
  const { data } = await api.post<DriverStop>(`/driver/stops/${id}/fail/`, input)
  return data
}

export async function setStopLocation(
  id: Uuid,
  input: { latitude: string; longitude: string; accuracy: number },
): Promise<DriverStop> {
  const { data } = await api.post<DriverStop>(`/driver/stops/${id}/set-location/`, input)
  return data
}

export async function getReport(params: {
  date_from?: string
  date_to?: string
  courier?: Uuid
}): Promise<DeliveryReport> {
  const { data } = await api.get<DeliveryReport>('/delivery/report/', { params: cleanParams(params) })
  return data
}

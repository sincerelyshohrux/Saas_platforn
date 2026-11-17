import { keepPreviousData, useMutation, useQuery, useQueryClient } from '@tanstack/react-query'

import type { Uuid } from '@/shared/api/types'

import * as deliveryApi from './api'
import type { TripInput, VehicleInput } from './types'

export const deliveryKeys = { all: ['delivery'] as const, driver: ['driver'] as const }

function useInvalidate() {
  const queryClient = useQueryClient()
  return () =>
    Promise.all(
      [deliveryKeys.all, ['orders'], ['customers'], ['debts']].map((queryKey) =>
        queryClient.invalidateQueries({ queryKey }),
      ),
    )
}

export function useVehicles() {
  return useQuery({ queryKey: [...deliveryKeys.all, 'vehicles'], queryFn: deliveryApi.listVehicles })
}

export function useSaveVehicle() {
  const invalidate = useInvalidate()
  return useMutation({
    mutationFn: ({
      id,
      input,
    }: {
      id: Uuid | null
      input: Partial<VehicleInput> & { is_active?: boolean }
    }) => deliveryApi.saveVehicle(id, input),
    onSuccess: invalidate,
  })
}

export function useQueue(enabled = true, region?: string) {
  return useQuery({
    queryKey: [...deliveryKeys.all, 'queue', region],
    queryFn: () => deliveryApi.getQueue(region),
    enabled,
  })
}

export function useTrips(params: { date?: string; status?: string }) {
  return useQuery({
    queryKey: [...deliveryKeys.all, 'trips', params],
    queryFn: () => deliveryApi.listTrips(params),
    placeholderData: keepPreviousData,
  })
}

export function useTrip(id: Uuid | null) {
  return useQuery({
    queryKey: [...deliveryKeys.all, 'trip', id],
    queryFn: () => deliveryApi.getTrip(id as Uuid),
    enabled: id !== null,
  })
}

export function useSaveTrip() {
  const invalidate = useInvalidate()
  return useMutation({
    mutationFn: ({ id, input }: { id: Uuid | null; input: TripInput }) =>
      id ? deliveryApi.updateTrip(id, input) : deliveryApi.createTrip(input),
    onSuccess: invalidate,
  })
}

export function useTripAction() {
  const invalidate = useInvalidate()
  return useMutation({
    mutationFn: ({ id, action }: { id: Uuid; action: 'auto-order' | 'cancel' }) =>
      deliveryApi.tripAction(id, action),
    onSuccess: invalidate,
  })
}

export function useReorder() {
  const invalidate = useInvalidate()
  return useMutation({
    mutationFn: ({ id, stopIds }: { id: Uuid; stopIds: Uuid[] }) => deliveryApi.reorderTrip(id, stopIds),
    onSuccess: invalidate,
  })
}

export function useCashHandover() {
  const invalidate = useInvalidate()
  return useMutation({
    mutationFn: ({ id, input }: { id: Uuid; input: { handed_amount: string; note: string } }) =>
      deliveryApi.cashHandover(id, input),
    onSuccess: invalidate,
  })
}

/** Delivery map: refreshed every 15 s. */
export function useLive(date: string) {
  return useQuery({
    queryKey: [...deliveryKeys.all, 'live', date],
    queryFn: () => deliveryApi.getLive(date),
    refetchInterval: 15_000,
    placeholderData: keepPreviousData,
  })
}

export function useTrack(id: Uuid | null) {
  return useQuery({
    queryKey: [...deliveryKeys.all, 'track', id],
    queryFn: () => deliveryApi.getTrack(id as Uuid),
    enabled: id !== null,
    refetchInterval: 30_000,
  })
}

// ---------------------------------------------------------------------------------------------- driver

export function useDriverTrips(date: string) {
  return useQuery({
    queryKey: [...deliveryKeys.driver, 'trips', date],
    queryFn: () => deliveryApi.driverTrips(date),
    refetchInterval: 60_000,
  })
}

export function useDriverTrip(id: Uuid) {
  return useQuery({
    queryKey: [...deliveryKeys.driver, 'trip', id],
    queryFn: () => deliveryApi.driverTrip(id),
  })
}

export function useDriverAction() {
  const queryClient = useQueryClient()
  return useMutation({
    mutationFn: (run: () => Promise<unknown>) => run(),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: deliveryKeys.driver }),
  })
}

export function useDeliveryReport(params: { date_from: string; date_to: string; courier?: string }) {
  return useQuery({
    queryKey: [...deliveryKeys.all, 'report', params],
    queryFn: () => deliveryApi.getReport(params),
    placeholderData: keepPreviousData,
  })
}

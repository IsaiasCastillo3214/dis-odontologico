import type { Booking, BookingStatus } from '../types'
import { chileToday, isoDateChile } from './format'

export const BOOKING_STATUS_LABELS: Record<BookingStatus, string> = {
  SCHEDULED: 'Agendada',
  CONFIRMED: 'Confirmada',
  ARRIVED: 'Llegó',
  WAITING: 'En espera',
  IN_PROGRESS: 'En atención',
  COMPLETED: 'Finalizada',
  NO_SHOW: 'No asistió',
  CANCELLED: 'Cancelada',
}

export const BOOKING_STATUS_CLASSES: Record<BookingStatus, string> = {
  SCHEDULED: 'status-scheduled',
  CONFIRMED: 'status-confirmed',
  ARRIVED: 'status-arrived',
  WAITING: 'status-waiting',
  IN_PROGRESS: 'status-in-progress',
  COMPLETED: 'status-completed',
  NO_SHOW: 'status-no-show',
  CANCELLED: 'status-cancelled',
}

export type FlowTarget = 'ARRIVED' | 'WAITING' | 'IN_PROGRESS' | 'COMPLETED' | 'NO_SHOW'

export const FLOW_ACTIONS: { target: FlowTarget; label: string; from: BookingStatus[]; role: 'reception' | 'clinical' }[] = [
  { target: 'ARRIVED', label: 'Registrar llegada', from: ['SCHEDULED', 'CONFIRMED'], role: 'reception' },
  { target: 'WAITING', label: 'Enviar a espera', from: ['ARRIVED'], role: 'reception' },
  { target: 'IN_PROGRESS', label: 'Iniciar atención', from: ['ARRIVED', 'WAITING'], role: 'clinical' },
  { target: 'COMPLETED', label: 'Finalizar atención', from: ['IN_PROGRESS'], role: 'clinical' },
  { target: 'NO_SHOW', label: 'Marcar inasistencia', from: ['SCHEDULED', 'CONFIRMED'], role: 'reception' },
]

export function canRunFlowAction(
  booking: Booking,
  target: FlowTarget,
  roles: { reception: boolean; clinical: boolean },
): boolean {
  const action = FLOW_ACTIONS.find((entry) => entry.target === target)
  if (!action || !action.from.includes(booking.status) || !roles[action.role]) return false
  if (isoDateChile(booking.start_at) > chileToday()) return false
  if (target === 'NO_SHOW' && new Date(booking.start_at).getTime() > Date.now()) return false
  return true
}

export function availableFlowActions(
  booking: Booking,
  roles: { reception: boolean; clinical: boolean },
) {
  return FLOW_ACTIONS.filter((action) => canRunFlowAction(booking, action.target, roles))
}

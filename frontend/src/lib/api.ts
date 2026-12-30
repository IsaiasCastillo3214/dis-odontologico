import type { AuthUser, Availability, Booking, BookingStatusEvent, Branch, Clinic, Health, Patient, PatientPayload, Professional, ProfessionalSchedule, ProfessionalBlock, SchedulePayload, BlockPayload, BlockReasonChoice } from '../types'

const API_BASE = '/api/v1'
let csrfToken = ''

function readCookie(name: string): string {
  const match = document.cookie.match(new RegExp(`(?:^|; )${name}=([^;]*)`))
  return match ? decodeURIComponent(match[1]) : ''
}

function detailMessage(value: unknown): string {
  if (typeof value === 'string') return value
  if (Array.isArray(value)) return value.map(detailMessage).join(' · ')
  if (value && typeof value === 'object') {
    const entries = Object.entries(value)
    return entries.map(([key, val]) => `${key === 'detail' ? '' : key + ': '}${detailMessage(val)}`).join(' · ')
  }
  return 'No se pudo completar la operación.'
}

export class ApiError extends Error {
  constructor(message: string, public readonly status: number) {
    super(message)
    this.name = 'ApiError'
  }
}

async function request<T>(path: string, options: RequestInit = {}): Promise<T> {
  const method = (options.method || 'GET').toUpperCase()
  const unsafe = !['GET', 'HEAD', 'OPTIONS'].includes(method)
  if (unsafe && !csrfToken) await refreshCsrf()

  const headers = new Headers(options.headers)
  headers.set('Accept', 'application/json')
  if (unsafe) headers.set('X-CSRFToken', csrfToken || readCookie('csrftoken'))
  if (options.body !== undefined && !headers.has('Content-Type')) {
    headers.set('Content-Type', 'application/json; charset=utf-8')
  }

  let response: Response
  try {
    response = await fetch(`${API_BASE}${path}`, {
      ...options,
      credentials: 'include',
      headers,
    })
  } catch {
    throw new ApiError('No fue posible conectar con Django. Verifica que el backend esté encendido.', 0)
  }

  const contentType = response.headers.get('content-type') || ''
  let data: unknown = null
  if (contentType.includes('application/json')) {
    try { data = await response.json() } catch { /* respuesta vacía */ }
  }
  if (!response.ok) {
    const errorText = detailMessage(data)
    throw new ApiError(
      errorText === 'No se pudo completar la operación.' ? `Error HTTP ${response.status}` : errorText,
      response.status,
    )
  }
  return data as T
}

export async function refreshCsrf(): Promise<string> {
  const response = await fetch(`${API_BASE}/auth/csrf/`, {
    method: 'GET', credentials: 'include', headers: { Accept: 'application/json' },
  })
  if (!response.ok) throw new ApiError('No fue posible obtener el token de seguridad CSRF.', response.status)
  const body = await response.json() as { csrf_token?: string }
  csrfToken = body.csrf_token || readCookie('csrftoken')
  return csrfToken
}

export async function login(username: string, password: string): Promise<AuthUser> {
  await refreshCsrf()
  const response = await request<{ user: AuthUser; csrf_token?: string }>('/auth/login/', {
    method: 'POST', body: JSON.stringify({ username, password }),
  })
  csrfToken = response.csrf_token || readCookie('csrftoken')
  return response.user
}

export async function me(): Promise<AuthUser> {
  return request<AuthUser>('/auth/me/')
}

export async function logout(): Promise<void> {
  await request('/auth/logout/', { method: 'POST' })
  csrfToken = ''
}

function query(params: Record<string, string | number | undefined>): string {
  const q = new URLSearchParams()
  Object.entries(params).forEach(([key, value]) => {
    if (value !== undefined && value !== '') q.set(key, String(value))
  })
  return `?${q.toString()}`
}

type Page<T> = { results: T[]; count: number; next: string | null }

async function allPages<T>(path: string): Promise<{ items: T[]; total: number }> {
  const first = await request<Page<T> | T[]>(path)
  if (Array.isArray(first)) return { items: first, total: first.length }
  let records = [...first.results]
  let next = first.next
  let pages = 1
  while (next && pages < 100) {
    // No permitir que un enlace de paginación cambie de origen o prefijo API.
    const nextUrl = new URL(next, window.location.origin)
    if (nextUrl.pathname.indexOf(`${API_BASE}/`) !== 0) break
    const page = await request<Page<T>>(`${nextUrl.pathname.slice(API_BASE.length)}${nextUrl.search}`)
    records = records.concat(page.results)
    next = page.next
    pages += 1
  }
  return { items: records, total: first.count }
}

export async function organizations(): Promise<Clinic[]> {
  const raw = await request<{ value?: Clinic[]; results?: Clinic[] } | Clinic[]>('/my-organizations/')
  if (Array.isArray(raw)) return raw
  return raw.value || raw.results || []
}

export async function professionals(branchId: string): Promise<Professional[]> {
  const raw = await request<{ results?: Professional[] } | Professional[]>(`/professionals/${query({ branch: branchId })}`)
  return Array.isArray(raw) ? raw : raw.results || []
}

export async function patients(branchId: string, search = ''): Promise<{ items: Patient[]; total: number }> {
  return allPages<Patient>(`/patients/${query({ branch: branchId, search, page_size: 100 })}`)
}

export async function createPatient(payload: PatientPayload): Promise<Patient> {
  return request<Patient>('/patients/', { method: 'POST', body: JSON.stringify(payload) })
}

export async function updatePatient(id: string, payload: Partial<PatientPayload>): Promise<Patient> {
  return request<Patient>(`/patients/${id}/`, { method: 'PATCH', body: JSON.stringify(payload) })
}

export async function bookings(branchId: string, date: string): Promise<{ items: Booking[]; total: number }> {
  return allPages<Booking>(`/bookings/${query({ branch: branchId, date, page_size: 100 })}`)
}

/** Trae todas las citas visibles de una sucursal para las vistas semana/mes/listado.
 * El backend actual filtra por sucursal y pagina (máximo 100 por página).
 * Para clínicas con miles de citas, evolucionar a filtros de rango en la API.
 */
export async function allBookings(branchId: string): Promise<{ items: Booking[]; total: number }> {
  return allPages<Booking>(`/bookings/${query({ branch: branchId, page_size: 100 })}`)
}

export async function availability(branchId: string, professionalId: string, date: string, duration: number): Promise<Availability> {
  const data = await agendaDay(branchId, professionalId, date, duration)
  return {total_slots:data.total_slots,
    slots:data.slots.filter(s=>s.status==='available').map(s=>({start_at:s.start_at,end_at:s.end_at,start_time:s.start_time,end_time:s.end_time}))}
}

export async function createBooking(payload: {
  branch: string; professional: string; patient: string; start_at: string; end_at: string; administrative_note: string; chair?: string; hold_token?: string
}): Promise<Booking> {
  return request<Booking>('/bookings/', { method: 'POST', body: JSON.stringify(payload) })
}

export async function confirmBooking(id: string): Promise<Booking> {
  return request<Booking>(`/bookings/${id}/confirm/`, { method: 'POST', body: '{}' })
}

export async function cancelBooking(id: string, cancellationReason: string): Promise<Booking> {
  return request<Booking>(`/bookings/${id}/cancel/`, {
    method: 'POST', body: JSON.stringify({ cancellation_reason: cancellationReason }),
  })
}

export async function rescheduleBooking(id: string, start_at: string, end_at: string, chair?: string, hold_token?: string): Promise<Booking> {
  return request<Booking>(`/bookings/${id}/`, {
    method: 'PATCH', body: JSON.stringify({ start_at, end_at, chair, hold_token }),
  })
}

export async function health(): Promise<Health> {
  return request<Health>('/health/')
}

export function professionalName(person: Professional): string {
  if (person.full_name) return person.full_name
  if (person.user && typeof person.user === 'object') {
    const name = `${person.user.first_name || ''} ${person.user.last_name || ''}`.trim()
    if (name) return name
  }
  const own = `${person.first_name || ''} ${person.last_name || ''}`.trim()
  return own || `Profesional ${person.id.slice(0, 8)}`
}

export function clinicBranches(clinic: Clinic): Branch[] {
  return clinic.branches || []
}

/** Gestiona el flujo operativo de la atención. El backend valida rol, fecha y estado. */
export async function transitionBooking(id: string, status: string): Promise<Booking> {
  return request<Booking>(`/bookings/${id}/transition/`, {
    method: 'POST', body: JSON.stringify({ status }),
  })
}

export async function bookingHistory(id: string): Promise<BookingStatusEvent[]> {
  return request<BookingStatusEvent[]>(`/bookings/${id}/history/`)
}


// Horarios 4.0: rutas administrativas independientes para evitar conflictos
// con las vistas públicas/solo lectura de appointments ya instaladas.
export async function schedules(branchId: string, professionalId: string): Promise<ProfessionalSchedule[]> {
  return request<ProfessionalSchedule[]>(`/schedule-management/schedules/${query({ branch: branchId, professional: professionalId })}`)
}
export async function createSchedule(payload: SchedulePayload): Promise<ProfessionalSchedule> {
  return request<ProfessionalSchedule>('/schedule-management/schedules/', {
    method: 'POST', body: JSON.stringify(payload),
  })
}
export async function updateSchedule(id: string, payload: Partial<SchedulePayload>): Promise<ProfessionalSchedule> {
  return request<ProfessionalSchedule>(`/schedule-management/schedules/${id}/`, {
    method: 'PATCH', body: JSON.stringify(payload),
  })
}
export async function deactivateSchedule(id: string): Promise<ProfessionalSchedule> {
  return request<ProfessionalSchedule>(`/schedule-management/schedules/${id}/`, { method: 'DELETE' })
}
/** Opciones reales del modelo Django; las etiquetas visibles no son valores válidos. */
export async function blockReasonChoices(branchId: string): Promise<BlockReasonChoice[]> {
  return request<BlockReasonChoice[]>(`/schedule-management/block-reasons/${query({ branch: branchId })}`)
}
export async function blocks(branchId: string, professionalId: string): Promise<ProfessionalBlock[]> {
  return request<ProfessionalBlock[]>(`/schedule-management/blocks/${query({ branch: branchId, professional: professionalId })}`)
}
export async function createBlock(payload: BlockPayload): Promise<ProfessionalBlock> {
  return request<ProfessionalBlock>('/schedule-management/blocks/', {
    method: 'POST', body: JSON.stringify(payload),
  })
}
export async function updateBlock(id: string, payload: Partial<BlockPayload>): Promise<ProfessionalBlock> {
  return request<ProfessionalBlock>(`/schedule-management/blocks/${id}/`, {
    method: 'PATCH', body: JSON.stringify(payload),
  })
}
export async function deactivateBlock(id: string): Promise<ProfessionalBlock> {
  return request<ProfessionalBlock>(`/schedule-management/blocks/${id}/`, { method: 'DELETE' })
}

// Ficha clínica 1.0 - Las comprobaciones de autorización se hacen en Django.
import type {
  ClinicalEligiblePatient, ClinicalHistory, ClinicalHistoryField,
  ClinicalNote, ClinicalAudit, ClinicalAppointment,
} from '../types'

export async function clinicalPatients(branchId: string): Promise<ClinicalEligiblePatient[]> {
  return request<ClinicalEligiblePatient[]>(`/clinical/eligible-patients/${query({ branch: branchId })}`)
}
export async function clinicalHistory(branchId: string, patientId: string): Promise<ClinicalHistory> {
  return request<ClinicalHistory>(`/clinical/patients/${patientId}/history/${query({ branch: branchId })}`)
}
export async function saveClinicalHistory(
  branchId: string, patientId: string, updates: Partial<Record<ClinicalHistoryField, string>>,
  expectedUpdatedAt: string | null,
): Promise<ClinicalHistory> {
  return request<ClinicalHistory>(`/clinical/patients/${patientId}/history/${query({ branch: branchId })}`, {
    method: 'PATCH', body: JSON.stringify({ ...updates, expected_updated_at: expectedUpdatedAt }),
  })
}
export async function clinicalNotes(branchId: string, patientId: string): Promise<ClinicalNote[]> {
  return request<ClinicalNote[]>(`/clinical/patients/${patientId}/notes/${query({ branch: branchId })}`)
}
export async function createClinicalNote(branchId: string, patientId: string, appointment: string, content: string): Promise<ClinicalNote> {
  return request<ClinicalNote>(`/clinical/patients/${patientId}/notes/${query({ branch: branchId })}`, {
    method: 'POST', body: JSON.stringify({ appointment, content }),
  })
}
export async function amendClinicalNote(branchId: string, noteId: string, reason: string, correction: string): Promise<void> {
  await request(`/clinical/notes/${noteId}/amendments/${query({ branch: branchId })}`, {
    method: 'POST', body: JSON.stringify({ reason, correction }),
  })
}
export async function clinicalAudit(branchId: string, patientId: string): Promise<ClinicalAudit[]> {
  return request<ClinicalAudit[]>(`/clinical/patients/${patientId}/audit/${query({ branch: branchId })}`)
}
export async function clinicalAppointments(branchId: string, patientId: string): Promise<ClinicalAppointment[]> {
  return request<ClinicalAppointment[]>(`/clinical/patients/${patientId}/appointments/${query({ branch: branchId })}`)
}

// Odontograma 1.0 - protege la historia clínica con la misma sesión/CSRF.
import type { OdontogramChange, OdontogramSnapshot } from '../types'
export async function odontogram(branchId: string, patientId: string): Promise<OdontogramSnapshot> {
  return request<OdontogramSnapshot>(`/clinical/patients/${patientId}/odontogram/${query({ branch: branchId })}`)
}
export async function saveOdontogramChange(branchId: string, patientId: string, payload: OdontogramChange): Promise<OdontogramSnapshot> {
  return request<OdontogramSnapshot>(`/clinical/patients/${patientId}/odontogram/${query({ branch: branchId })}`, {
    method: 'POST', body: JSON.stringify(payload),
  })
}

// Diagnósticos y Planes de Tratamiento 1.0: todos los endpoints validan permiso clínico en Django.
import type { TreatmentOverview, DiagnosisPayload, ProcedurePayload, DiagnosisStatus, PlanStatus, ProcedureStatus } from '../types'
const txPath = (branchId: string, patientId: string) =>
  `/clinical/patients/${patientId}/treatment/${query({ branch: branchId })}`
const txSubPath = (branchId: string, patientId: string, suffix: string) =>
  `/clinical/patients/${patientId}/treatment/${suffix}/${query({ branch: branchId })}`

export function treatmentOverview(branchId: string, patientId: string): Promise<TreatmentOverview> {
  return request<TreatmentOverview>(txPath(branchId, patientId))
}
export function createDiagnosis(branchId: string, patientId: string, payload: DiagnosisPayload): Promise<TreatmentOverview> {
  return request<TreatmentOverview>(txSubPath(branchId, patientId, 'diagnoses'), {
    method: 'POST', body: JSON.stringify(payload),
  })
}
export function updateDiagnosisStatus(branchId: string, patientId: string, id: string,
  status: DiagnosisStatus, reason: string): Promise<TreatmentOverview> {
  return request<TreatmentOverview>(txSubPath(branchId, patientId, `diagnoses/${id}/status`), {
    method: 'POST', body: JSON.stringify({ status, reason }),
  })
}
export function createTreatmentPlan(branchId: string, patientId: string,
  title: string, objective: string): Promise<TreatmentOverview> {
  return request<TreatmentOverview>(txSubPath(branchId, patientId, 'plans'), {
    method: 'POST', body: JSON.stringify({ title, objective }),
  })
}
export function updateTreatmentPlan(branchId: string, patientId: string, id: string,
  status: PlanStatus, expected_version: number, reason = ''): Promise<TreatmentOverview> {
  return request<TreatmentOverview>(txSubPath(branchId, patientId, `plans/${id}/status`), {
    method: 'POST', body: JSON.stringify({ status, expected_version, reason }),
  })
}
export function addTreatmentProcedure(branchId: string, patientId: string, id: string,
  payload: ProcedurePayload): Promise<TreatmentOverview> {
  return request<TreatmentOverview>(txSubPath(branchId, patientId, `plans/${id}/items`), {
    method: 'POST', body: JSON.stringify(payload),
  })
}
export function updateTreatmentProcedure(branchId: string, patientId: string, planId: string, itemId: string,
  status: ProcedureStatus, expected_version: number, reason = '', appointment = ''): Promise<TreatmentOverview> {
  return request<TreatmentOverview>(txSubPath(branchId, patientId, `plans/${planId}/items/${itemId}/status`), {
    method: 'POST', body: JSON.stringify({ status, expected_version, reason, ...(appointment ? { appointment } : {}) }),
  })
}

// Presupuestos odontológicos 1.0. La autorización se valida en el backend.
import type { Estimate, EstimateCollection, EstimateDraft, EstimateStatus } from '../types'
const estimatePath = (branchId: string, patientId: string, rest = '') =>
  `/clinical/patients/${patientId}/estimates/${rest}${query({ branch: branchId })}`

export function estimates(branchId: string, patientId: string): Promise<EstimateCollection> {
  return request<EstimateCollection>(estimatePath(branchId, patientId))
}
export function createEstimate(branchId: string, patientId: string, plan_id: string): Promise<Estimate> {
  return request<Estimate>(estimatePath(branchId, patientId), {
    method: 'POST', body: JSON.stringify({ plan_id }),
  })
}
export function saveEstimate(branchId: string, patientId: string, id: string, payload: EstimateDraft): Promise<Estimate> {
  return request<Estimate>(estimatePath(branchId, patientId, `${id}/update/`), {
    method: 'POST', body: JSON.stringify(payload),
  })
}
export function estimateStatus(branchId: string, patientId: string, id: string, expected_version: number,
  status: EstimateStatus, reason = '', method = '', reference = ''): Promise<Estimate> {
  return request<Estimate>(estimatePath(branchId, patientId, `${id}/status/`), {
    method: 'POST', body: JSON.stringify({ expected_version, status, reason,
      ...(status === 'ACCEPTED' ? { decision_method: method, decision_reference: reference } : {}),
    }),
  })
}

// Administración 1.0: cuentas, permisos y clínicas. La API aplica autorización real.
import type { AdminOverview, AdminUser, AdminNewUser, AdminUserUpdate,
  AdminBranch, AdminOrganization, AdminEvent } from '../types'
const adminQuery = (org: string) => query({ organization: org })
export function adminOverview(organization = ''): Promise<AdminOverview> {
  return request<AdminOverview>(`/administration/overview/${adminQuery(organization)}`)
}
export function adminUsers(organization: string): Promise<AdminUser[]> {
  return request<{ results: AdminUser[] }>(`/administration/users/${adminQuery(organization)}`)
    .then(data => data.results)
}
export function adminCreateUser(payload: AdminNewUser): Promise<AdminUser> {
  return request<AdminUser>('/administration/users/', { method: 'POST', body: JSON.stringify(payload) })
}
export function adminUpdateUser(id: string, organization: string, payload: AdminUserUpdate): Promise<AdminUser> {
  return request<AdminUser>(`/administration/users/${id}/${adminQuery(organization)}`,
    { method: 'PATCH', body: JSON.stringify(payload) })
}
export function adminCreateBranch(payload: {
  organization: string; name: string; code: string; address: string; commune: string; region: string
}): Promise<AdminBranch> {
  return request<AdminBranch>('/administration/branches/', { method: 'POST', body: JSON.stringify(payload) })
}
export function adminUpdateBranch(id: string, payload: Partial<AdminBranch>): Promise<AdminBranch> {
  return request<AdminBranch>(`/administration/branches/${id}/`,
    { method: 'PATCH', body: JSON.stringify(payload) })
}
export function adminCreateOrganization(payload: {
  name: string; legal_name: string; tax_id: string; email: string; phone: string
}): Promise<AdminOrganization> {
  return request<AdminOrganization>('/administration/organizations/',
    { method: 'POST', body: JSON.stringify(payload) })
}
export function adminUpdateOrganization(id: string, payload: Partial<AdminOrganization>): Promise<AdminOrganization> {
  return request<AdminOrganization>(`/administration/organizations/${id}/`,
    { method: 'PATCH', body: JSON.stringify(payload) })
}
export function adminEvents(organization: string): Promise<AdminEvent[]> {
  return request<{ results: AdminEvent[] }>(`/administration/events/${adminQuery(organization)}`)
    .then(data => data.results)
}

// Administración 1.1: API separada del panel 1.0, pero con el mismo control CSRF.
import type {
  AdminProfessional, AdminProfessionalPayload, AdminSpecialty,
  AdminService, AdminServicePayload, AdminTariff, AdminTariffPayload,
} from '../types'

const catalogQuery = (organization: string) => query({ organization })
export async function catalogProfessionals(organization: string): Promise<AdminProfessional[]> {
  const data = await request<{results: AdminProfessional[]}>(`/administration/catalog/professionals/${catalogQuery(organization)}`)
  return data.results
}
export function catalogCreateProfessional(payload: AdminProfessionalPayload): Promise<AdminProfessional> {
  return request<AdminProfessional>('/administration/catalog/professionals/', {
    method: 'POST', body: JSON.stringify(payload),
  })
}
export function catalogUpdateProfessional(id: string, organization: string,
  payload: Partial<Omit<AdminProfessionalPayload, 'user' | 'organization'>> & { is_active?: boolean }): Promise<AdminProfessional> {
  return request<AdminProfessional>(`/administration/catalog/professionals/${id}/${catalogQuery(organization)}`, {
    method: 'PATCH', body: JSON.stringify(payload),
  })
}
export async function catalogSpecialties(organization: string): Promise<{results: AdminSpecialty[]; can_manage: boolean}> {
  return request<{results: AdminSpecialty[]; can_manage: boolean}>(`/administration/catalog/specialties/${catalogQuery(organization)}`)
}
export function catalogCreateSpecialty(payload: {organization: string; code: string; name: string; description: string}): Promise<AdminSpecialty> {
  return request<AdminSpecialty>('/administration/catalog/specialties/', {method: 'POST', body: JSON.stringify(payload)})
}
export function catalogUpdateSpecialty(id: string, organization: string,
  payload: Partial<Pick<AdminSpecialty, 'name' | 'description' | 'is_active'>>): Promise<AdminSpecialty> {
  return request<AdminSpecialty>(`/administration/catalog/specialties/${id}/${catalogQuery(organization)}`,
    {method: 'PATCH', body: JSON.stringify(payload)})
}
export async function catalogServices(organization: string): Promise<AdminService[]> {
  const data = await request<{results: AdminService[]}>(`/administration/catalog/services/${catalogQuery(organization)}`)
  return data.results
}
export function catalogCreateService(payload: AdminServicePayload): Promise<AdminService> {
  return request<AdminService>('/administration/catalog/services/', {method: 'POST', body: JSON.stringify(payload)})
}
export function catalogUpdateService(id: string, organization: string,
  payload: Partial<Omit<AdminServicePayload, 'organization' | 'code'>> & {is_active?: boolean}): Promise<AdminService> {
  return request<AdminService>(`/administration/catalog/services/${id}/${catalogQuery(organization)}`,
    {method: 'PATCH', body: JSON.stringify(payload)})
}
export async function catalogTariffs(organization: string): Promise<AdminTariff[]> {
  const data = await request<{results: AdminTariff[]}>(`/administration/catalog/tariffs/${catalogQuery(organization)}`)
  return data.results
}
export function catalogCreateTariff(payload: AdminTariffPayload): Promise<AdminTariff> {
  return request<AdminTariff>('/administration/catalog/tariffs/', {method: 'POST', body: JSON.stringify(payload)})
}
export function catalogUpdateTariff(id: string, organization: string,
  payload: {is_active?: boolean; valid_until?: string | null}): Promise<AdminTariff> {
  return request<AdminTariff>(`/administration/catalog/tariffs/${id}/${catalogQuery(organization)}`,
    {method: 'PATCH', body: JSON.stringify(payload)})
}


// Caja 1.0 — operaciones administrativas internas por sucursal.
import type { CashOverview, CashPayment, CashSession, CashCloseResult, CashMethod } from '../types'

export function cashOverview(branch: string): Promise<CashOverview> {
  return request<CashOverview>(`/cash/overview/${query({branch})}`)
}
export function cashOpenSession(branch: string, opening_cash_clp: number, opening_note: string): Promise<CashSession> {
  return request<CashSession>('/cash/sessions/', {method:'POST', body:JSON.stringify({branch,opening_cash_clp,opening_note})})
}
export function cashCloseSession(branch: string, session: string, declared_cash_clp: number, closing_note: string): Promise<CashCloseResult> {
  return request<CashCloseResult>(`/cash/sessions/${session}/close/`, {method:'POST',body:JSON.stringify({branch,declared_cash_clp,closing_note})})
}
export function cashRegisterPayment(payload: {branch:string;estimate_id:string;amount_clp:number;method:CashMethod;reference:string;note:string;client_token:string}): Promise<CashPayment> {
  return request<CashPayment>('/cash/payments/', {method:'POST',body:JSON.stringify(payload)})
}
export function cashVoidPayment(branch: string, payment: string, reason: string): Promise<CashPayment> {
  return request<CashPayment>(`/cash/payments/${payment}/void/`, {method:'POST',body:JSON.stringify({branch,reason})})
}


// Administración 1.2: sillones opcionales, agenda visual y retenciones de cinco minutos.
export type AgendaChair = { id: string; branch: string; name: string; is_active: boolean }
export type AgendaAssignment = {
  id: string; chair: string; professional: string; weekday: number;
  start_time: string; end_time: string; valid_from: string; valid_until: string | null; is_active: boolean
}
export type AgendaSlot = {
  start_at: string; end_at: string; start_time: string; end_time: string;
  status: 'available' | 'held' | 'blocked'; chairs: Array<{id: string; name: string}>
}
export type AgendaDay = { date: string; status: 'off' | 'blocked' | 'available'; free_slots: number }
export type AgendaHold = {
  token: string; expires_at: string; start_at: string; end_at: string; chair: string | null
}
export async function agendaDay(branch: string, professional: string, date: string, duration: number, booking?: string): Promise<{
  date: string; has_schedule: boolean; chairs_enabled: boolean; slots: AgendaSlot[]; total_slots: number
}> {
  return request(`/agenda-resources/availability/${query({ branch, professional, date, duration, booking })}`)
}
export async function agendaMonth(branch: string, professional: string, month: string, duration: number, booking?: string): Promise<{days: AgendaDay[]}> {
  return request(`/agenda-resources/month/${query({ branch, professional, month, duration, booking })}`)
}
export async function agendaCreateHold(body: {
  branch: string; professional: string; start_at: string; end_at: string; chair?: string; booking?: string
}): Promise<AgendaHold> {
  return request('/agenda-resources/holds/', { method:'POST', body:JSON.stringify(body) })
}
export async function agendaReleaseHold(token: string): Promise<void> {
  await request(`/agenda-resources/holds/${token}/`, { method:'DELETE' })
}
export async function agendaSettings(branch: string): Promise<{branch:string;use_chairs:boolean;can_edit:boolean}> {
  return request(`/agenda-resources/settings/${query({branch})}`)
}
export async function agendaUpdateSettings(branch: string, use_chairs: boolean) {
  return request<{branch:string;use_chairs:boolean}>('/agenda-resources/settings/', {
    method:'PATCH',body:JSON.stringify({branch,use_chairs}),
  })
}
export async function agendaChairs(branch: string): Promise<AgendaChair[]> {
  return request(`/agenda-resources/chairs/${query({branch})}`)
}
export async function agendaCreateChair(branch: string, name: string): Promise<AgendaChair> {
  return request('/agenda-resources/chairs/', {method:'POST',body:JSON.stringify({branch,name})})
}
export async function agendaUpdateChair(id: string, payload: {name?:string;is_active?:boolean}): Promise<AgendaChair> {
  return request(`/agenda-resources/chairs/${id}/`, {method:'PATCH',body:JSON.stringify(payload)})
}
export async function agendaAssignments(branch: string): Promise<AgendaAssignment[]> {
  return request(`/agenda-resources/assignments/${query({branch})}`)
}
export async function agendaCreateAssignment(body: {
  branch: string; chair: string; professional: string; weekday: number;
  start_time: string; end_time: string; valid_from: string; valid_until: string | null
}): Promise<AgendaAssignment> {
  return request('/agenda-resources/assignments/', {method:'POST',body:JSON.stringify(body)})
}
export async function agendaDeleteAssignment(id: string): Promise<void> {
  await request(`/agenda-resources/assignments/${id}/`, {method:'DELETE'})
}
export async function agendaMySchedules(branch: string): Promise<Pick<ProfessionalSchedule,'id'|'weekday'|'start_time'|'end_time'|'valid_from'|'valid_until'|'is_active'>[]> {
  return request(`/agenda-resources/my-schedules/${query({branch})}`)
}

// Presupuestos 1.1: catálogo vigente para paciente y sucursal autorizados.
export type EstimateTariffOption = {
  id: string; service_id: string; service_code: string; service_name: string;
  price_clp: number; valid_from: string; valid_until: string | null
}
export function estimateCatalogTariffs(branchId: string, patientId: string): Promise<{
  as_of: string; results: EstimateTariffOption[]
}> {
  return request<{as_of: string; results: EstimateTariffOption[]}>(estimatePath(branchId, patientId, 'tariffs/'))
}
export function applyEstimateTariff(branchId: string, patientId: string,
  estimateId: string, expected_version: number, line_id: string, tariff_id: string): Promise<Estimate> {
  return request<Estimate>(estimatePath(branchId, patientId, `${estimateId}/apply-tariff/`), {
    method: 'POST', body: JSON.stringify({expected_version, line_id, tariff_id}),
  })
}

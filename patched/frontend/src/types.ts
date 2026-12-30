export type View = 'dashboard' | 'agenda' | 'flow' | 'patients' | 'schedules' | 'my-schedule' | 'clinical' | 'administration' | 'cash'

export type AuthUser = {
  id: string
  username: string
  first_name?: string
  last_name?: string
  is_staff: boolean
  is_superuser: boolean
  has_professional_profile?: boolean
}

export type Branch = {
  id: string
  name: string
  code?: string
  address?: string
  commune?: string
  region?: string
}

export type Clinic = {
  id: string
  name: string
  roles?: { code: string; name: string }[]
  all_branches_access?: boolean
  branches: Branch[]
}

export type Professional = {
  id: string
  full_name?: string
  first_name?: string
  last_name?: string
  user?: { first_name?: string; last_name?: string } | string
  is_active?: boolean
}

export type Patient = {
  id: string
  organization: string
  document_type: 'RUT' | 'PASSPORT' | 'OTHER' | 'NONE'
  document_number: string
  first_name: string
  paternal_last_name: string
  maternal_last_name: string
  full_name: string
  birth_date: string | null
  phone: string
  email: string
  is_active: boolean
  branches: Branch[]
}

export type PatientPayload = {
  organization: string
  branch_ids: string[]
  document_type: Patient['document_type']
  document_number: string
  first_name: string
  paternal_last_name: string
  maternal_last_name: string
  birth_date?: string | null
  phone: string
  email: string
  is_active: boolean
}

export type BookingStatus = 'SCHEDULED' | 'CONFIRMED' | 'CANCELLED' | 'ARRIVED' | 'WAITING' | 'IN_PROGRESS' | 'COMPLETED' | 'NO_SHOW'

export type Booking = {
  id: string
  branch: string
  branch_name: string
  organization: string
  professional: string
  professional_name: string
  patient: string
  patient_name: string
  start_at: string
  end_at: string
  status: BookingStatus
  chair?: string | null
  chair_name?: string | null
  status_name: string
  administrative_note: string
  cancellation_reason: string
  arrived_at?: string | null
  waiting_at?: string | null
  started_at?: string | null
  completed_at?: string | null
  no_show_at?: string | null
}

export type Slot = {
  start_at: string
  end_at: string
  start_time: string
  end_time: string
}

export type Availability = {
  total_slots: number
  slots: Slot[]
}

export type Health = {
  service: string
  status: string
  database?: string
}

export type BookingStatusEvent = {
  id: string
  from_status: string
  to_status: BookingStatus
  changed_by_username: string
  note: string
  created_at: string
}

/** Jornada semanal configurable por sucursal. Lunes=0, domingo=6. */
export type ProfessionalSchedule = {
  id: string
  branch: string
  professional: string
  weekday: number
  start_time: string
  end_time: string
  valid_from: string
  valid_until: string | null
  is_active: boolean
}

/** Ausencia, descanso o cierre puntual en la agenda profesional. */
export type ProfessionalBlock = {
  id: string
  branch: string | null
  professional: string
  start_at: string
  end_at: string
  reason: string
  notes: string
  is_active: boolean
}
export type SchedulePayload = Omit<ProfessionalSchedule, 'id'>
/** Valor real almacenado en BD y etiqueta para el selector de motivos. */
export type BlockReasonChoice = { value: string; label: string }

export type BlockPayload = {
  branch: string
  professional: string
  date: string
  start_time: string
  end_time: string
  reason: string
  notes: string
  is_active?: boolean
}

/** Ficha clínica 1.0: información sensible, accesible solo desde la API clínica. */
export type ClinicalEligiblePatient = { id: string; full_name: string; document_number: string }
export type ClinicalHistory = {
  id: string | null
  allergies: string
  medications: string
  medical_conditions: string
  surgeries: string
  dental_history: string
  clinical_alerts: string
  updated_at: string | null
  updated_by: string | null
}
export type ClinicalHistoryField = 'allergies' | 'medications' | 'medical_conditions' | 'surgeries' | 'dental_history' | 'clinical_alerts'
export type ClinicalNoteAmendment = {
  id: string; reason: string; correction: string; amended_by: string; created_at: string
}
export type ClinicalNote = {
  id: string; appointment: string; author: string; content: string; created_at: string
  amendments: ClinicalNoteAmendment[]
}
export type ClinicalAudit = { id: string; changed_fields: ClinicalHistoryField[]; changed_by: string; created_at: string }
export type ClinicalAppointment = { id: string; status: string; start_at: string }

// Odontograma 1.0: una posición FDI sin evaluación NO implica diente presente o sano.
export type ToothState = 'UNASSESSED' | 'PRESENT' | 'MISSING' | 'EXTRACTED' | 'AGENESIS' | 'UNERUPTED' | 'IMPACTED' | 'IMPLANT'
export type ToothFinding = 'CARIES' | 'RESTORATION' | 'SEALANT' | 'CROWN' | 'ENDODONTIC' | 'FRACTURE' | 'WEAR' | 'MOBILITY' | 'OTHER'
export type ToothSurface = 'WHOLE' | 'M' | 'D' | 'V' | 'L' | 'O' | 'I'
export type OdontogramAction = 'SET_STATE' | 'ADD_FINDING' | 'RESOLVE_FINDING' | 'ADD_SUPERNUMERARY' | 'VOID_EVENT'
export type OdontogramFinding = {
  id: string; tooth_code: string; finding: ToothFinding; surface: ToothSurface
  note: string; author: string; created_at: string
}
export type OdontogramTooth = {
  code: string; dentition: 'PERMANENT' | 'PRIMARY'; reference_tooth: string
  state: ToothState; findings: OdontogramFinding[]; last_update: string | null
}
export type OdontogramEvent = {
  id: string; action: OdontogramAction; tooth_code: string; reference_tooth: string
  state: string; finding: string; surface: string; target_event: string | null
  note: string; author: string; created_at: string; voided: boolean
}
export type OdontogramSnapshot = {
  patient_id: string; version: number; updated_at: string | null; updated_by: string | null
  teeth: OdontogramTooth[]; events_total: number; events: OdontogramEvent[]
}
export type OdontogramChange =
  | { action: 'SET_STATE'; tooth_code: string; state: Exclude<ToothState,'UNASSESSED'>; note: string; expected_version: number }
  | { action: 'ADD_FINDING'; tooth_code: string; finding: ToothFinding; surface: ToothSurface; note: string; expected_version: number }
  | { action: 'RESOLVE_FINDING'; tooth_code: string; target_event: string; note: string; expected_version: number }
  | { action: 'ADD_SUPERNUMERARY'; reference_tooth: string; note: string; expected_version: number }
  | { action: 'VOID_EVENT'; target_event: string; note: string; expected_version: number }

/** Diagnósticos y planes 1.0 — nunca se eliminan registros clínicos desde la API. */
export type DiagnosisStatus = 'ACTIVE' | 'RESOLVED' | 'ENTERED_IN_ERROR'
export type PlanStatus = 'DRAFT' | 'ACTIVE' | 'COMPLETED' | 'CANCELLED'
export type ProcedureStatus = 'PENDING' | 'IN_PROGRESS' | 'COMPLETED' | 'CANCELLED'
export type ProcedurePriority = 'ROUTINE' | 'IMPORTANT' | 'URGENT'
export type DiagnosisEntry = {
  id: string; label: string; tooth_code: string; odontogram_event_id: string | null
  code_system: string; code: string; note: string; status: DiagnosisStatus
  author: string; created_at: string
  events: { id: string; action: string; reason: string; author: string; created_at: string }[]
}
export type ProcedureEntry = {
  id: string; diagnosis: string | null; description: string; tooth_code: string
  priority: ProcedurePriority; estimated_sessions: number; status: ProcedureStatus
  created_at: string; completed_at: string | null
}
export type PlanEvent = {
  id: string; action: string; item: string | null; author: string
  from_status: string; to_status: string; reason: string
  appointment: string | null; created_at: string
}
export type TreatmentPlanEntry = {
  id: string; title: string; objective: string; status: PlanStatus; version: number
  author: string; created_at: string; updated_at: string
  items: ProcedureEntry[]; events: PlanEvent[]
}
export type TreatmentOverview = {
  patient_id: string; branch_id: string
  diagnoses: DiagnosisEntry[]; plans: TreatmentPlanEntry[]
}
export type DiagnosisPayload = {
  label: string; tooth_code?: string; odontogram_event_id?: string
  note?: string; code_system?: string; code?: string
}
export type ProcedurePayload = {
  description: string; tooth_code?: string; diagnosis?: string
  priority: ProcedurePriority; estimated_sessions: number; expected_version: number
}

/** Presupuestos clínicos 1.0 — importes enteros en CLP, sin cálculo automático de impuestos. */
export type EstimateStatus = 'DRAFT' | 'ISSUED' | 'ACCEPTED' | 'REJECTED' | 'VOIDED'
export type EstimateLine = {
  id: string; treatment_item: string; description: string; tooth_code: string
  quantity: number; unit_price: number; line_total: number
}
export type EstimateEvent = {
  id: string; action: string; author: string; reason: string
  from_status: string; to_status: string; snapshot: Record<string, unknown>; created_at: string
}
export type Estimate = {
  id: string; number: string; branch_id: string; patient_id: string; plan_id: string
  plan_version: number; plan_title: string; status: EstimateStatus; version: number; currency: 'CLP'
  valid_until: string; notes: string; subtotal: number; discount_amount: number; total: number
  created_by: string; created_at: string; updated_at: string; issued_at: string | null
  decided_at: string | null; lines: EstimateLine[]; events: EstimateEvent[]
}
export type EstimateCollection = { patient_id: string; branch_id: string; estimates: Estimate[] }
export type EstimateDraft = {
  expected_version: number; notes: string; valid_until: string; discount_amount: number
  lines: Pick<EstimateLine, 'id' | 'quantity' | 'unit_price'>[]
}

/** Administración 1.0: los permisos se vuelven a comprobar en Django. */
export type AdminOrganization = {
  id: string; name: string; legal_name: string; tax_id: string;
  email: string; phone: string; is_active: boolean
}
export type AdminBranch = Branch & {
  organization: string; code: string; address: string; commune: string;
  region: string; is_active: boolean
}
export type AdminUser = {
  id: string; membership_id: string; username: string; email: string;
  first_name: string; last_name: string; is_active: boolean;
  membership_active: boolean; roles: string[];
  all_branches_access: boolean; branches: string[]
}
export type AdminRole = { code: string; name: string }
export type AdminOverview = {
  organization: AdminOrganization; organizations: AdminOrganization[];
  branches: AdminBranch[]; roles: AdminRole[]; members_count: number;
  users_active: number; can_create_organization: boolean; can_assign_admin: boolean
}
export type AdminEvent = {
  id: string; action: string; target_type: string; target_id: string;
  actor: string; summary: string; details: Record<string, unknown>; created_at: string
}
export type AdminNewUser = {
  organization: string; username: string; email: string; password: string;
  first_name: string; last_name: string; roles: string[];
  branches: string[]; all_branches_access: boolean
}
export type AdminUserUpdate = Partial<Pick<AdminUser,
  'first_name' | 'last_name' | 'email' | 'is_active' | 'membership_active' |
  'roles' | 'branches' | 'all_branches_access'>>

/** Administración 1.1 - perfiles profesionales existentes y catálogo administrativo. */
export type AdminProfessional = {
  user_id: string; username: string; full_name: string;
  user_active: boolean; membership_active: boolean;
  professional_id: string | null; rut: string; profession: string;
  registration_number: string; is_active: boolean; specialties: string[];
  branches: string[]; all_branches_access: boolean; shared_profile: boolean
}
export type AdminProfessionalPayload = {
  organization: string; user: string; rut: string; profession: string;
  registration_number: string; specialties: string[]; branches: string[];
  all_branches_access: boolean
}
export type AdminSpecialty = {
  id: string; code: string; name: string; description: string; is_active: boolean
}
export type AdminService = {
  id: string; organization: string; code: string; name: string; category: string;
  description: string; default_duration_minutes: number; is_active: boolean
}
export type AdminServicePayload = {
  organization: string; code: string; name: string; category: string;
  description: string; default_duration_minutes: number
}
export type AdminTariff = {
  id: string; service: string; service_name: string; service_code: string;
  branch: string; branch_name: string; price_clp: number; valid_from: string;
  valid_until: string | null; is_active: boolean
}
export type AdminTariffPayload = {
  organization: string; service: string; branch: string; price_clp: number;
  valid_from: string; valid_until: string | null; replace_previous: boolean
}


// Caja 1.0. No incluye documentos tributarios ni pagos en línea.
export type CashMethod = 'CASH' | 'TRANSFER' | 'CARD'
export type CashSession = {
  id:string; branch:string; status:'OPEN'|'CLOSED'; opening_cash_clp:number;
  expected_cash_clp:number|null; declared_cash_clp:number|null;
  opened_by:string; opened_at:string; closed_at:string|null; closing_note:string;
}
export type CashPayment = {
  id:string; session_id:string; estimate_id:string; estimate_number:string; patient_id:string;
  amount_clp:number; method:CashMethod; reference:string; note:string;
  status:'ACTIVE'|'VOIDED'; registered_by:string; registered_at:string;
  voided_at:string|null; void_reason:string;
}
export type CashReceivable = {
  id:string; number:string; patient_id:string; patient_name:string;
  total_clp:number; paid_clp:number; balance_clp:number;
}
export type CashSummary = {
  cash_clp:number; transfer_clp:number; card_clp:number; total_clp:number; expected_cash_clp:number;
}
export type CashOverview = {
  branch:string; open_session:CashSession|null; summary:CashSummary|null;
  sessions:CashSession[]; payments:CashPayment[]; receivables:CashReceivable[];
  can_manage_sessions:boolean;
}
export type CashCloseResult = {
  session:CashSession; difference_cash_clp:number; summary:CashSummary;
}

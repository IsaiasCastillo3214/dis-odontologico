export type View = 'dashboard' | 'agenda' | 'patients'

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

export type BookingStatus = 'SCHEDULED' | 'CONFIRMED' | 'CANCELLED'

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
  status_name: string
  administrative_note: string
  cancellation_reason: string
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

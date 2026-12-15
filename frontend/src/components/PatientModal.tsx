import { useState, type FormEvent } from 'react'
import { LoaderCircle, Save } from 'lucide-react'
import Modal from './Modal'
import { ApiError, createPatient, updatePatient } from '../lib/api'
import type { Branch, Patient, PatientPayload } from '../types'

type Props = {
  patient?: Patient
  organizationId: string
  branch: Branch
  onClose: () => void
  onSaved: () => Promise<void> | void
}

export default function PatientModal({ patient, organizationId, branch, onClose, onSaved }: Props) {
  const [form, setForm] = useState<PatientPayload>({
    organization: organizationId,
    branch_ids: patient?.branches.map((b) => b.id) || [branch.id],
    document_type: patient?.document_type || 'NONE',
    document_number: patient?.document_number || '',
    first_name: patient?.first_name || '',
    paternal_last_name: patient?.paternal_last_name || '',
    maternal_last_name: patient?.maternal_last_name || '',
    birth_date: patient?.birth_date || null,
    phone: patient?.phone || '',
    email: patient?.email || '',
    is_active: patient?.is_active ?? true,
  })
  const [saving, setSaving] = useState(false)
  const [error, setError] = useState('')

  function set<K extends keyof PatientPayload>(key: K, value: PatientPayload[K]) {
    setForm((prev) => ({ ...prev, [key]: value }))
  }

  async function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault()
    setSaving(true)
    setError('')
    try {
      if (patient) {
        // Recepción puede editar datos de contacto, pero cambiar sucursales requiere administrador.
        const { branch_ids: _ignored, organization: _org, ...rest } = form
        void _ignored; void _org
        await updatePatient(patient.id, rest)
      } else {
        await createPatient(form)
      }
      await onSaved()
    } catch (err) {
      setError(err instanceof ApiError ? err.message : 'No se pudo guardar el paciente.')
    } finally {
      setSaving(false)
    }
  }

  return (
    <Modal title={patient ? 'Editar paciente' : 'Nuevo paciente'} eyebrow="Ficha administrativa" onClose={onClose} wide>
      <form onSubmit={(e) => { void submit(e) }} className="form-stack">
        {error && <div className="form-error" role="alert">{error}</div>}
        <div className="form-grid">
          <label className="field field-span2"><span>Nombres *</span>
            <input required maxLength={100} value={form.first_name} onChange={(e) => set('first_name', e.target.value)} placeholder="Ej. María José" />
          </label>
          <label className="field"><span>Apellido paterno *</span>
            <input required maxLength={100} value={form.paternal_last_name} onChange={(e) => set('paternal_last_name', e.target.value)} />
          </label>
          <label className="field"><span>Apellido materno</span>
            <input maxLength={100} value={form.maternal_last_name} onChange={(e) => set('maternal_last_name', e.target.value)} />
          </label>
          <label className="field"><span>Tipo de documento</span>
            <select value={form.document_type} onChange={(e) => {
              const value = e.target.value as Patient['document_type']
              setForm((prev) => ({ ...prev, document_type: value, document_number: value === 'NONE' ? '' : prev.document_number }))
            }}>
              <option value="NONE">Sin documento</option>
              <option value="RUT">RUT chileno</option>
              <option value="PASSPORT">Pasaporte</option>
              <option value="OTHER">Otro documento</option>
            </select>
          </label>
          <label className="field"><span>Número de documento</span>
            <input value={form.document_number} disabled={form.document_type === 'NONE'} maxLength={40} onChange={(e) => set('document_number', e.target.value)} placeholder="Ej. 12.345.678-5" />
          </label>
          <label className="field"><span>Fecha de nacimiento</span>
            <input type="date" max="2099-12-31" value={form.birth_date || ''} onChange={(e) => set('birth_date', e.target.value || null)} />
          </label>
          <label className="field"><span>Teléfono</span>
            <input maxLength={30} value={form.phone} onChange={(e) => set('phone', e.target.value)} placeholder="Ej. +56 9 1234 5678" />
          </label>
          <label className="field field-span2"><span>Correo electrónico</span>
            <input type="email" value={form.email} onChange={(e) => set('email', e.target.value)} placeholder="correo@ejemplo.cl" />
          </label>
        </div>
        <div className="form-context">
          <strong>Sucursal: {branch.name}</strong>
          <span>{patient ? 'Las sucursales asociadas se administran desde el panel de administración.' : 'El paciente quedará asociado a esta sucursal.'}</span>
        </div>
        <div className="modal-actions">
          <button type="button" className="btn btn-secondary" onClick={onClose}>Cancelar</button>
          <button type="submit" disabled={saving} className="btn btn-primary">
            {saving ? <LoaderCircle size={17} className="spin" /> : <Save size={17} />}
            {patient ? 'Guardar cambios' : 'Crear paciente'}
          </button>
        </div>
      </form>
    </Modal>
  )
}

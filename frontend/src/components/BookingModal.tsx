import { useEffect, useState, type FormEvent } from 'react'
import { CalendarClock, LoaderCircle, Check, Info } from 'lucide-react'
import Modal from './Modal'
import { ApiError, availability, createBooking, professionalName, rescheduleBooking } from '../lib/api'
import { chileToday, timeChile } from '../lib/format'
import type { Availability, Booking, Branch, Patient, Professional, Slot } from '../types'

type Props = {
  branch: Branch
  professionals: Professional[]
  patients: Patient[]
  booking?: Booking
  initialDate?: string
  initialProfessional?: string
  initialSlot?: Slot
  onClose: () => void
  onSaved: () => Promise<void> | void
}

export default function BookingModal({ branch, professionals, patients, booking, initialDate, initialProfessional, initialSlot, onClose, onSaved }: Props) {
  const [professional, setProfessional] = useState(booking?.professional || initialProfessional || professionals[0]?.id || '')
  const [patientId, setPatientId] = useState(booking?.patient || '')
  const [date, setDate] = useState(initialDate || (booking ? booking.start_at.substring(0, 10) : chileToday()))
  const [duration, setDuration] = useState(booking ? Math.round((new Date(booking.end_at).getTime() - new Date(booking.start_at).getTime()) / 60000) : 30)
  const [note, setNote] = useState(booking?.administrative_note || '')
  const [slots, setSlots] = useState<Availability | null>(null)
  const [selectedSlot, setSelectedSlot] = useState(initialSlot?.start_at || '')
  const [loadingSlots, setLoadingSlots] = useState(false)
  const [saving, setSaving] = useState(false)
  const [error, setError] = useState('')

  useEffect(() => {
    let ignore = false
    if (!professional || !date) return
    setLoadingSlots(true)
    setSlots(null)
    setError('')
    availability(branch.id, professional, date, duration)
      .then((data) => {
        if (ignore) return
        setSlots(data)
        const exists = data.slots.some((slot) => slot.start_at === selectedSlot)
        if (!exists) setSelectedSlot('')
      })
      .catch((e: unknown) => { if (!ignore) setError(e instanceof Error ? e.message : 'No se pudo consultar la disponibilidad.') })
      .finally(() => { if (!ignore) setLoadingSlots(false) })
    return () => { ignore = true }
    // La selección inicial se valida contra cada carga de disponibilidad.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [branch.id, professional, date, duration])

  async function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault()
    const slot = slots?.slots.find((candidate) => candidate.start_at === selectedSlot)
    if (!slot) { setError('Selecciona un horario disponible.'); return }
    setSaving(true)
    setError('')
    try {
      if (booking) {
        await rescheduleBooking(booking.id, slot.start_at, slot.end_at)
      } else {
        if (!patientId) throw new Error('Selecciona un paciente.')
        await createBooking({
          branch: branch.id,
          professional,
          patient: patientId,
          start_at: slot.start_at,
          end_at: slot.end_at,
          administrative_note: note,
        })
      }
      await onSaved()
    } catch (err) {
      setError(err instanceof Error ? err.message : 'No se pudo guardar la cita.')
    } finally {
      setSaving(false)
    }
  }

  return (
    <Modal title={booking ? 'Reprogramar cita' : 'Nueva reserva'} eyebrow="Agenda odontológica" onClose={onClose} wide>
      <form onSubmit={(e) => { void submit(e) }} className="form-stack">
        {error && <div className="form-error" role="alert">{error}</div>}
        {booking && <div className="form-context"><strong>{booking.patient_name}</strong><span>Cita actual: {timeChile(booking.start_at)}–{timeChile(booking.end_at)} · {booking.status_name}</span></div>}
        <div className="form-grid">
          <label className="field"><span>Profesional *</span>
            <select required value={professional} disabled={!!booking} onChange={(e) => { setProfessional(e.target.value); setSelectedSlot('') }}>
              {professionals.map((p) => <option key={p.id} value={p.id}>{professionalName(p)}</option>)}
            </select>
          </label>
          {!booking && <label className="field"><span>Paciente *</span>
            <select required value={patientId} onChange={(e) => setPatientId(e.target.value)}>
              <option value="">Selecciona un paciente</option>
              {patients.filter((p) => p.is_active).map((p) => <option key={p.id} value={p.id}>{p.full_name}</option>)}
            </select>
          </label>}
          <label className="field"><span>Fecha de atención *</span>
            <input required type="date" min={chileToday()} value={date} onChange={(e) => { setDate(e.target.value); setSelectedSlot('') }} />
          </label>
          <label className="field"><span>Duración</span>
            <select value={duration} onChange={(e) => { setDuration(Number(e.target.value)); setSelectedSlot('') }}>
              {[15, 30, 45, 60, 90, 120].map((minutes) => <option key={minutes} value={minutes}>{minutes} minutos</option>)}
            </select>
          </label>
        </div>

        <div className="slots-header"><strong>Horarios disponibles</strong><span>{loadingSlots ? 'Consultando…' : `${slots?.total_slots || 0} alternativas`}</span></div>
        <div className="slots-selection" aria-label="Horarios disponibles">
          {loadingSlots ? <div className="loading-inline"><LoaderCircle size={18} className="spin" /> Consultando agenda…</div> :
            slots?.slots.length ? slots.slots.map((slot) => (
              <button type="button" className={`slot-button ${selectedSlot === slot.start_at ? 'selected' : ''}`} key={slot.start_at} onClick={() => setSelectedSlot(slot.start_at)}>
                {selectedSlot === slot.start_at && <Check size={13} />}
                {slot.start_time}
              </button>
            )) : <div className="empty-inline"><CalendarClock size={17} /> Sin horarios para esta combinación. Prueba otra fecha o profesional.</div>}
        </div>
        {!booking && <label className="field"><span>Nota administrativa (opcional)</span>
          <textarea rows={2} maxLength={250} value={note} onChange={(e) => setNote(e.target.value)} placeholder="Indicaciones administrativas, no información clínica" />
        </label>}
        <p className="privacy-note"><Info size={14} /> No registrar diagnósticos ni antecedentes médicos en las notas administrativas.</p>
        <div className="modal-actions">
          <button type="button" className="btn btn-secondary" onClick={onClose}>Cancelar</button>
          <button type="submit" className="btn btn-primary" disabled={saving || loadingSlots || !selectedSlot || (!booking && !patientId)}>
            {saving ? <LoaderCircle size={16} className="spin" /> : <CalendarClock size={17} />}
            {booking ? 'Confirmar nuevo horario' : 'Guardar reserva'}
          </button>
        </div>
      </form>
    </Modal>
  )
}

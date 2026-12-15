import { useMemo, useState } from 'react'
import {
  Activity, ArrowRight, CalendarDays, CheckCircle2, ChevronLeft, ChevronRight,
  ClipboardCheck, Clock3, DoorOpen, Eye, Filter, LoaderCircle, RefreshCcw,
  Search, Stethoscope, UserCheck, UserRoundX, UsersRound,
} from 'lucide-react'
import type { Booking, Professional } from '../types'
import { BOOKING_STATUS_LABELS, availableFlowActions, type FlowTarget } from '../lib/bookingFlow'
import { addDays, chileToday, fullDate, initials, timeChile } from '../lib/format'
import * as api from '../lib/api'

interface Props {
  date: string
  setDate: (value: string) => void
  bookings: Booking[]
  professionals: Professional[]
  loading: boolean
  busy: boolean
  roles: { reception: boolean; clinical: boolean }
  onOpen: (booking: Booking) => void
  onTransition: (booking: Booking, target: FlowTarget) => void
  onRefresh: () => void
}

const lanes = [
  { id: 'arrivals', name: 'Por llegar', hint: 'Agendadas y confirmadas', icon: CalendarDays, statuses: ['SCHEDULED', 'CONFIRMED'] },
  { id: 'waiting', name: 'Recepción y espera', hint: 'Pacientes presentes', icon: UsersRound, statuses: ['ARRIVED', 'WAITING'] },
  { id: 'care', name: 'En atención', hint: 'Atenciones en curso', icon: Stethoscope, statuses: ['IN_PROGRESS'] },
  { id: 'done', name: 'Cerradas', hint: 'Finalizadas e inasistencias', icon: ClipboardCheck, statuses: ['COMPLETED', 'NO_SHOW', 'CANCELLED'] },
] as const

export default function FlowBoard({ date, setDate, bookings, professionals, loading, busy, roles, onOpen, onTransition, onRefresh }: Props) {
  const [query, setQuery] = useState('')
  const [professionalId, setProfessionalId] = useState('')
  const [showCancelled, setShowCancelled] = useState(false)
  const visible = useMemo(() => {
    const word = query.trim().toLocaleLowerCase('es-CL')
    return bookings.filter((booking) =>
      (showCancelled || booking.status !== 'CANCELLED') &&
      (!professionalId || booking.professional === professionalId) &&
      (!word || `${booking.patient_name} ${booking.professional_name}`.toLocaleLowerCase('es-CL').includes(word)),
    ).sort((a, b) => a.start_at.localeCompare(b.start_at))
  }, [bookings, query, professionalId, showCancelled])

  const counts = {
    pending: visible.filter((b) => b.status === 'SCHEDULED' || b.status === 'CONFIRMED').length,
    arrived: visible.filter((b) => b.status === 'ARRIVED').length,
    waiting: visible.filter((b) => b.status === 'WAITING').length,
    inProgress: visible.filter((b) => b.status === 'IN_PROGRESS').length,
    completed: visible.filter((b) => b.status === 'COMPLETED').length,
    absent: visible.filter((b) => b.status === 'NO_SHOW').length,
  }
  return <div className="flow-workspace">
    <div className="flow-hero">
      <div><span className="eyebrow">OPERACIÓN CLÍNICA · AGENDA 3.0</span><h2>La jornada, en movimiento.</h2><p>Recepción, sala de espera y atención conectadas en un mismo lugar.</p></div>
      <div className="flow-hero-orb"><Activity size={42} /></div>
    </div>
    <div className="flow-toolbar surface">
      <div className="flow-date-bar">
        <button type="button" className="btn btn-secondary btn-small" onClick={() => setDate(chileToday())}>Hoy</button>
        <button type="button" className="icon-button" aria-label="Día anterior" onClick={() => setDate(addDays(date, -1))}><ChevronLeft size={20} /></button>
        <div className="flow-date-title"><strong>{fullDate(date)}</strong><small>Selecciona el día que deseas gestionar</small></div>
        <button type="button" className="icon-button" aria-label="Día siguiente" onClick={() => setDate(addDays(date, 1))}><ChevronRight size={20} /></button>
        <input aria-label="Seleccionar fecha de atenciones" type="date" value={date} onChange={(e) => { if (e.target.value) setDate(e.target.value) }} />
      </div>
      <button className="btn btn-secondary btn-small" type="button" onClick={onRefresh}><RefreshCcw size={15} /> Actualizar</button>
    </div>
    {date > chileToday() && <div className="flow-hint"><CalendarDays size={17} /> Puedes revisar citas futuras; los movimientos de atención se habilitan el día de la consulta.</div>}
    <div className="flow-metrics">
      {[
        { label: 'Por llegar', value: counts.pending, icon: Clock3, tone: 'indigo' },
        { label: 'En recepción', value: counts.arrived, icon: UserCheck, tone: 'sky' },
        { label: 'En espera', value: counts.waiting, icon: UsersRound, tone: 'amber' },
        { label: 'Atendiendo', value: counts.inProgress, icon: Stethoscope, tone: 'violet' },
        { label: 'Finalizadas', value: counts.completed, icon: CheckCircle2, tone: 'mint' },
        { label: 'Inasistencias', value: counts.absent, icon: UserRoundX, tone: 'rose' },
      ].map(({ label, value, icon: Icon, tone }) => <div key={label} className={`flow-metric flow-metric-${tone}`}><Icon size={19} /><span>{label}</span><strong>{value}</strong></div>)}
    </div>
    <div className="flow-filters surface">
      <label className="flow-search"><Search size={18} /><input type="search" value={query} onChange={(e) => setQuery(e.target.value)} placeholder="Buscar paciente o profesional..." aria-label="Buscar atenciones" /></label>
      <label className="flow-prof"><Filter size={15} /><select aria-label="Filtrar profesional en atenciones" value={professionalId} onChange={(e) => setProfessionalId(e.target.value)}><option value="">Todos los profesionales</option>{professionals.map((p) => <option key={p.id} value={p.id}>{api.professionalName(p)}</option>)}</select></label>
      <label className="flow-toggle"><input type="checkbox" checked={showCancelled} onChange={(e) => setShowCancelled(e.target.checked)} /> Incluir canceladas</label>
    </div>
    <div className="flow-lanes">
      {lanes.map((lane) => {
        const Icon = lane.icon
        const items = visible.filter((booking) => (lane.statuses as readonly string[]).includes(booking.status))
        return <section className={`flow-lane flow-lane-${lane.id}`} key={lane.id}>
          <div className="flow-lane-title"><div className="flow-lane-heading"><span className="flow-lane-icon"><Icon size={18} /></span><div><h3>{lane.name}</h3><small>{lane.hint}</small></div></div><span className="flow-lane-count">{items.length}</span></div>
          {loading ? <div className="flow-empty"><LoaderCircle size={22} className="spin" /> Cargando…</div> : items.length ? <div className="flow-cards">{items.map((booking) => {
            const actions = availableFlowActions(booking, roles)
            const first = actions.find((a) => a.target !== 'NO_SHOW')
            const noShow = actions.find((a) => a.target === 'NO_SHOW')
            return <article className={`flow-card flow-card-${booking.status.toLowerCase().replaceAll('_', '-')}`} key={booking.id}>
              <div className="flow-card-top"><span className="flow-card-time"><Clock3 size={13} /> {timeChile(booking.start_at)}–{timeChile(booking.end_at)}</span><span className={`flow-status flow-status-${booking.status.toLowerCase().replaceAll('_', '-')}`}>{BOOKING_STATUS_LABELS[booking.status]}</span></div>
              <div className="flow-card-person"><div className="flow-avatar">{initials(booking.patient_name)}</div><div><strong>{booking.patient_name}</strong><small>{booking.professional_name}</small></div></div>
              <div className="flow-card-actions">
                <button className="flow-detail-button" type="button" onClick={() => onOpen(booking)} title="Abrir ficha de la cita"><Eye size={16} /> Detalles</button>
                {first && <button className="flow-next-button" type="button" disabled={busy} onClick={() => onTransition(booking, first.target)}>{first.target === 'ARRIVED' ? <DoorOpen size={15} /> : <ArrowRight size={15} />}{first.label}</button>}
                {noShow && <button className="flow-no-show-button" type="button" disabled={busy} onClick={() => { if (window.confirm(`¿Registrar inasistencia de ${booking.patient_name}?`)) onTransition(booking, 'NO_SHOW') }} title="Registrar paciente ausente"><UserRoundX size={16} /></button>}
              </div>
            </article>
          })}</div> : <div className="flow-empty"><Icon size={24} /><strong>Sin pacientes aquí</strong><span>Las citas aparecerán según su estado.</span></div>}
        </section>
      })}
    </div>
    <div className="flow-bottom-note"><CheckCircle2 size={16} /> Los movimientos se guardan en Django con usuario, fecha y hora. La información clínica detallada se incorporará en Ficha Clínica.</div>
  </div>
}

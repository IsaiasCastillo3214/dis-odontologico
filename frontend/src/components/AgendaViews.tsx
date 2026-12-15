import { useMemo, useState } from 'react'
import { CalendarCheck2, CalendarDays, ChevronRight, Clock3, ListFilter, Plus, Search, UsersRound } from 'lucide-react'
import type { Booking, BookingStatus } from '../types'
import { BOOKING_STATUS_LABELS } from '../lib/bookingFlow'
import { addDays, chileToday, dateChile, dateObject, isoDateChile, shortDate, timeChile, weekDates } from '../lib/format'

export type AgendaMode = 'day' | 'week' | 'month' | 'list'

type Props = {
  mode: Exclude<AgendaMode, 'day'>
  date: string
  bookings: Booking[]
  loading: boolean
  professionalFilter: string
  showCancelled: boolean
  onSelectDate: (date: string) => void
  onOpenBooking: (booking: Booking) => void
  onCreateBooking: (date: string) => void
}

const weekday = new Intl.DateTimeFormat('es-CL', { weekday: 'short' })
const weekdayLong = new Intl.DateTimeFormat('es-CL', { weekday: 'long' })
const monthDay = new Intl.DateTimeFormat('es-CL', { day: 'numeric' })
const TODAY = chileToday()

function byStart(a: Booking, b: Booking): number { return a.start_at.localeCompare(b.start_at) }

function statusLabel(booking: Booking) { return BOOKING_STATUS_LABELS[booking.status] }

function BookingMiniCard({ booking, onOpen }: { booking: Booking; onOpen: (b: Booking) => void }) {
  return (
    <button
      className={`agenda-mini-card ${`agenda-mini-${booking.status.toLowerCase().replaceAll('_', '-')}`}`}
      onClick={() => onOpen(booking)} type="button"
      title={`${timeChile(booking.start_at)} · ${booking.patient_name} · ${booking.professional_name}`}
    >
      <span className="agenda-mini-time">{timeChile(booking.start_at)}</span>
      <strong>{booking.patient_name}</strong>
      <small>{booking.professional_name}</small>
    </button>
  )
}

function LoadingAgenda() {
  return <div className="agenda-loading" role="status"><span className="agenda-loading-pulse" /> Cargando reservas de la sucursal…</div>
}

export default function AgendaViews({ mode, date, bookings, loading, professionalFilter, showCancelled, onSelectDate, onOpenBooking, onCreateBooking }: Props) {
  const [listQuery, setListQuery] = useState('')
  const [listStatus, setListStatus] = useState<'ALL' | BookingStatus>('ALL')
  const [listFrom, setListFrom] = useState('')
  const [listUntil, setListUntil] = useState('')
  const [listPage, setListPage] = useState(1)

  const visible = useMemo(() => bookings
    .filter((b) => (!professionalFilter || b.professional === professionalFilter) && (showCancelled || b.status !== 'CANCELLED'))
    .sort(byStart), [bookings, professionalFilter, showCancelled])

  const byDate = useMemo(() => {
    const result = new Map<string, Booking[]>()
    for (const booking of visible) {
      const key = isoDateChile(booking.start_at)
      const day = result.get(key) || []
      day.push(booking)
      result.set(key, day)
    }
    return result
  }, [visible])

  if (mode === 'week') {
    const week = weekDates(date)
    const weekCount = week.reduce((count, day) => count + (byDate.get(day)?.length || 0), 0)
    return <div className="agenda-overview">
      <div className="agenda-overview-summary"><div><span className="eyebrow">VISTA SEMANAL</span><h3>{shortDate(week[0])} — {dateChile(`${week[6]}T12:00:00-03:00`)}</h3><p>Selecciona un día para abrir su agenda detallada.</p></div><div className="agenda-overview-total"><CalendarCheck2 size={18} /><strong>{weekCount}</strong> citas</div></div>
      {loading ? <LoadingAgenda /> : <div className="agenda-week-scroll"><div className="agenda-week-grid">
        {week.map((day) => {
          const items = byDate.get(day) || []
          return <div className={`agenda-week-column ${day === TODAY ? 'agenda-week-today' : ''}`} key={day}>
            <button type="button" className="agenda-week-heading" onClick={() => onSelectDate(day)} title={`Ver agenda del ${day}`}>
              <span>{weekday.format(dateObject(day)).replace('.', '')}</span><strong>{monthDay.format(dateObject(day))}</strong><small>{items.length} {items.length === 1 ? 'cita' : 'citas'}</small>
            </button>
            <div className="agenda-week-items">
              {items.map((item) => <BookingMiniCard booking={item} key={item.id} onOpen={onOpenBooking} />)}
              {!items.length && <div className="agenda-no-bookings"><CalendarDays size={17} /><span>Sin citas</span></div>}
              <button type="button" className="agenda-add-mini" onClick={() => onCreateBooking(day)}><Plus size={14} /> Agendar</button>
            </div>
          </div>
        })}
      </div></div>}
      <p className="agenda-help-tip">Desliza horizontalmente para recorrer toda la semana en pantallas pequeñas.</p>
    </div>
  }

  if (mode === 'month') {
    const firstOfMonth = date.slice(0, 7) + '-01'
    const firstGridDay = weekDates(firstOfMonth)[0]
    const lastMonthDay = new Date(dateObject(firstOfMonth).getFullYear(), dateObject(firstOfMonth).getMonth() + 1, 0)
    const lastISO = `${lastMonthDay.getFullYear()}-${String(lastMonthDay.getMonth() + 1).padStart(2, '0')}-${String(lastMonthDay.getDate()).padStart(2, '0')}`
    const lastGridDay = weekDates(lastISO)[6]
    const gridCount = Math.max(35, Math.round((dateObject(lastGridDay).getTime() - dateObject(firstGridDay).getTime()) / 86400000) + 1)
    const days = Array.from({ length: gridCount }, (_, index) => addDays(firstGridDay, index))
    const count = visible.filter((b) => isoDateChile(b.start_at).slice(0, 7) === date.slice(0, 7)).length
    return <div className="agenda-overview">
      <div className="agenda-overview-summary"><div><span className="eyebrow">VISTA MENSUAL</span><h3 className="agenda-capitalize">{new Intl.DateTimeFormat('es-CL', { month: 'long', year: 'numeric' }).format(dateObject(date))}</h3><p>Un vistazo a todas las citas del mes.</p></div><div className="agenda-overview-total"><CalendarDays size={18} /><strong>{count}</strong> citas</div></div>
      {loading ? <LoadingAgenda /> : <div className="agenda-month-scroll"><div className="agenda-month-grid">
        {weekDates('2024-01-01').map((day) => <div key={day} className="agenda-month-weekday">{weekdayLong.format(dateObject(day))}</div>)}
        {days.map((day) => {
          const items = byDate.get(day) || []
          const inMonth = day.slice(0, 7) === date.slice(0, 7)
          return <div key={day} className={`agenda-month-cell ${inMonth ? '' : 'agenda-month-outside'} ${day === TODAY ? 'agenda-month-today' : ''}`}>
            <button type="button" onClick={() => onSelectDate(day)} className="agenda-month-day" title={`Abrir ${day}`}><span>{dateObject(day).getDate()}</span>{items.length > 0 && <small>{items.length}</small>}</button>
            <div className="agenda-month-events">{items.slice(0, 3).map((b) => <button type="button" key={b.id} onClick={() => onOpenBooking(b)} title={`${b.patient_name} · ${b.professional_name}`} className={`agenda-month-event agenda-month-${b.status.toLowerCase()}`}><span>{timeChile(b.start_at)}</span> {b.patient_name}</button>)}{items.length > 3 && <button type="button" className="agenda-more-link" onClick={() => onSelectDate(day)}>+{items.length - 3} más</button>}</div>
            {!items.length && inMonth && <button type="button" className="agenda-month-add" title={`Agendar ${day}`} onClick={() => onCreateBooking(day)}><Plus size={14} /></button>}
          </div>
        })}
      </div></div>}
      <p className="agenda-help-tip">Desliza horizontalmente para recorrer el calendario en pantallas pequeñas.</p>
      <div className="agenda-legend"><span><i className="agenda-legend-scheduled" /> Agendada</span><span><i className="agenda-legend-confirmed" /> Confirmada</span>{showCancelled && <span><i className="agenda-legend-cancelled" /> Cancelada</span>}</div>
    </div>
  }

  const effectiveStatus = !showCancelled && listStatus === 'CANCELLED' ? 'ALL' : listStatus
  const normalizedQuery = listQuery.trim().toLocaleLowerCase('es-CL')
  const filtered = visible.filter((b) => {
    if (effectiveStatus !== 'ALL' && b.status !== effectiveStatus) return false
    const bookingDay = isoDateChile(b.start_at)
    if (listFrom && bookingDay < listFrom) return false
    if (listUntil && bookingDay > listUntil) return false
    if (!normalizedQuery) return true
    return `${b.patient_name} ${b.professional_name} ${b.administrative_note}`.toLocaleLowerCase('es-CL').includes(normalizedQuery)
  })
  const ordered = [...filtered].sort((a, b) => {
    const aFuture = isoDateChile(a.start_at) >= TODAY
    const bFuture = isoDateChile(b.start_at) >= TODAY
    if (aFuture !== bFuture) return aFuture ? -1 : 1
    return aFuture ? byStart(a, b) : byStart(b, a)
  })
  const perPage = 20
  const pageCount = Math.max(1, Math.ceil(ordered.length / perPage))
  const page = Math.min(listPage, pageCount)
  const paged = ordered.slice((page - 1) * perPage, page * perPage)
  const resetPage = () => setListPage(1)

  return <div className="agenda-overview agenda-list-view">
    <div className="agenda-overview-summary"><div><span className="eyebrow">LISTADO GENERAL</span><h3>Reserva bajo control.</h3><p>Busca rápidamente cualquier cita de la sucursal, sin limitarte al día actual.</p></div><div className="agenda-overview-total"><UsersRound size={18} /><strong>{filtered.length}</strong> registros</div></div>
    <div className="agenda-list-filters">
      <label className="agenda-list-search"><Search size={18} /><input type="search" value={listQuery} onChange={(e) => { setListQuery(e.target.value); resetPage() }} placeholder="Buscar paciente o profesional…" aria-label="Buscar reserva" /></label>
      <label className="agenda-list-select"><ListFilter size={16} /><select aria-label="Filtrar estado" value={effectiveStatus} onChange={(e) => { setListStatus(e.target.value as typeof listStatus); resetPage() }}><option value="ALL">Todos los estados</option><option value="SCHEDULED">Agendadas</option><option value="CONFIRMED">Confirmadas</option><option value="ARRIVED">Llegaron</option><option value="WAITING">En espera</option><option value="IN_PROGRESS">En atención</option><option value="COMPLETED">Finalizadas</option><option value="NO_SHOW">Inasistencias</option><option value="CANCELLED" disabled={!showCancelled}>Canceladas</option></select></label>
      <label className="agenda-filter-date">Desde <input type="date" value={listFrom} onChange={(e) => { setListFrom(e.target.value); resetPage() }} aria-label="Fecha desde" /></label>
      <label className="agenda-filter-date">Hasta <input type="date" value={listUntil} onChange={(e) => { setListUntil(e.target.value); resetPage() }} aria-label="Fecha hasta" /></label>
    </div>
    {loading ? <LoadingAgenda /> : paged.length > 0 ? <>
      <div className="table-scroll"><table className="data-table agenda-overview-table"><thead><tr><th>Fecha y horario</th><th>Paciente</th><th>Profesional</th><th>Estado</th><th>Detalle</th></tr></thead><tbody>{paged.map((b) => <tr key={b.id}><td><strong>{dateChile(b.start_at)}</strong><small><Clock3 size={13} /> {timeChile(b.start_at)}–{timeChile(b.end_at)}</small></td><td className="agenda-list-name">{b.patient_name}</td><td>{b.professional_name}</td><td><span className={`agenda-list-status agenda-list-${b.status.toLowerCase()}`}>{statusLabel(b)}</span></td><td><button type="button" className="agenda-table-action" onClick={() => onOpenBooking(b)} aria-label={`Ver cita de ${b.patient_name}`}><ChevronRight size={18} /></button></td></tr>)}</tbody></table></div>
      <div className="agenda-list-pagination"><span>Mostrando {(page - 1) * perPage + 1}–{Math.min(page * perPage, ordered.length)} de {ordered.length}</span><div><button type="button" className="btn btn-secondary btn-small" onClick={() => setListPage(page - 1)} disabled={page <= 1}>Anterior</button><span>{page} / {pageCount}</span><button type="button" className="btn btn-secondary btn-small" onClick={() => setListPage(page + 1)} disabled={page >= pageCount}>Siguiente</button></div></div>
    </> : <div className="agenda-list-empty"><CalendarCheck2 size={31} /><strong>No encontramos reservas</strong><p>Prueba cambiando los filtros o crea una nueva cita.</p><button className="btn btn-secondary" onClick={() => { setListQuery(''); setListStatus('ALL'); setListFrom(''); setListUntil(''); resetPage() }} type="button">Limpiar filtros</button></div>}
  </div>
}

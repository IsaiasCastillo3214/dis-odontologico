import { useCallback, useEffect, useMemo, useState, type FormEvent, type ReactNode } from 'react'
import {
  Activity, ArrowDownLeft, ArrowRight, Bell, CalendarCheck, CalendarClock, CalendarDays,
  CheckCircle2, ChevronDown, ChevronLeft, ChevronRight, CircleHelp, Clock3, ClipboardList,
  CreditCard, FileBarChart2, FlaskConical, HeartPulse, LayoutDashboard, LoaderCircle,
  LogOut, Menu, MoreHorizontal, Plus, RefreshCcw, Search, Settings2, ShieldCheck,
  Stethoscope, UserRound, UsersRound, X, MapPin, Building2, AlertCircle, CircleCheck, List,
  ClipboardCheck, History, FileHeart,
} from 'lucide-react'
import type { LucideIcon } from 'lucide-react'
import * as api from './lib/api'
import { addDays, addMonths, chileToday, dateChile, dateObject, fullDate, initials, shortDate, timeChile, weekDates } from './lib/format'
import type { AuthUser, Availability, Booking, BookingStatus, BookingStatusEvent, Branch, Clinic, Patient, Professional, Slot, View } from './types'
import PatientModal from './components/PatientModal'
import BookingModal from './components/BookingModal'
import Modal from './components/Modal'
import AgendaViews, { type AgendaMode } from './components/AgendaViews'
import FlowBoard from './components/FlowBoard'
import ScheduleManager from './components/ScheduleManager'
import ClinicalWorkspace from './components/ClinicalWorkspace'
import AdministrationWorkspace from './components/AdministrationWorkspace'
import CashWorkspace from './components/CashWorkspace'
import MyScheduleViewer from './components/MyScheduleViewer'
import './agenda_resources_styles.css'
import './cash_styles.css'
import { BOOKING_STATUS_LABELS, BOOKING_STATUS_CLASSES, availableFlowActions, type FlowTarget } from './lib/bookingFlow' 

type Toast = { message: string; kind: 'success' | 'error' }
type BookingForm = { booking?: Booking; date?: string; professional?: string; slot?: Slot }
const TODAY = chileToday()

const navItems: { id: View; label: string; icon: LucideIcon }[] = [
  { id: 'dashboard', label: 'Panel principal', icon: LayoutDashboard },
  { id: 'agenda', label: 'Agenda clínica', icon: CalendarDays },
  { id: 'flow', label: 'Atenciones del día', icon: ClipboardCheck },
  { id: 'patients', label: 'Pacientes', icon: UsersRound },
  { id: 'schedules', label: 'Horarios profesionales', icon: Settings2 },
  { id: 'my-schedule', label: 'Mi jornada', icon: CalendarClock },
  { id: 'administration', label: 'Administración', icon: ShieldCheck },
  { id: 'clinical', label: 'Ficha clínica', icon: FileHeart },
  { id: 'cash', label: 'Caja y pagos', icon: CreditCard },
]
const nextItems: { label: string; icon: LucideIcon }[] = [
  { label: 'Laboratorio', icon: FlaskConical },
  { label: 'Reportes', icon: FileBarChart2 },
]

function statusInfo(booking: Booking) {
  return { name: BOOKING_STATUS_LABELS[booking.status], className: BOOKING_STATUS_CLASSES[booking.status] }
}

function Avatar({ name, size = 'normal' }: { name: string; size?: 'normal' | 'large' }) {
  return <div className={`avatar avatar-${size}`} aria-hidden="true">{initials(name)}</div>
}

function StatusPill({ booking }: { booking: Booking }) {
  const status = statusInfo(booking)
  return <span className={`status-pill ${status.className}`}><span className="status-bullet" />{status.name}</span>
}

function MiniEmpty({ icon: Icon, title, text }: { icon: LucideIcon; title: string; text: string }) {
  return <div className="mini-empty"><div className="mini-empty-icon"><Icon size={20} /></div><strong>{title}</strong><p>{text}</p></div>
}

function Login({ onLogin }: { onLogin: (user: AuthUser) => void }) {
  const [username, setUsername] = useState('')
  const [password, setPassword] = useState('')
  const [pending, setPending] = useState(false)
  const [error, setError] = useState('')

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    setPending(true)
    setError('')
    try {
      const user = await api.login(username.trim(), password)
      onLogin(user)
    } catch (err) {
      setError(err instanceof Error ? err.message : 'No fue posible iniciar sesión.')
    } finally {
      setPending(false)
    }
  }

  return (
    <div className="login-screen">
      <div className="login-art">
        <div className="login-ambient ambient-one" />
        <div className="login-ambient ambient-two" />
        <div className="brand-login"><div className="brand-mark"><HeartPulse size={25} /></div><div>DIS <span>Odontológico</span></div></div>
        <div className="login-art-copy"><span className="art-kicker"><span className="art-kicker-dot" /> UNA NUEVA FORMA DE GESTIONAR</span><h1>Más tiempo para<br /><em>lo que importa.</em></h1><p>Tus pacientes, profesionales y agenda en una experiencia clínica más simple, conectada y segura.</p>
          <div className="art-feature"><div><CalendarCheck size={21} /></div><span><strong>Agenda inteligente</strong><small>Disponibilidad en tiempo real</small></span></div>
          <div className="art-feature"><div><ShieldCheck size={21} /></div><span><strong>Información protegida</strong><small>Acceso según clínica y sucursal</small></span></div>
        </div>
        <div className="login-art-footer">DIS · Sistema de Información Dental</div>
      </div>
      <div className="login-side">
        <div className="login-form-wrap">
          <div className="login-mobile-logo"><HeartPulse size={21} /> DIS Odontológico</div>
          <div className="login-heading"><div className="small-intro">BIENVENIDO DE VUELTA</div><h2>Inicia sesión</h2><p>Ingresa con tus credenciales del sistema clínico.</p></div>
          <form className="login-form" onSubmit={(e) => { void submit(e) }}>
            {error && <div className="form-error" role="alert"><AlertCircle size={16} />{error}</div>}
            <label className="field"><span>Nombre de usuario</span><input autoFocus required autoComplete="username" value={username} onChange={(e) => setUsername(e.target.value)} placeholder="Tu usuario" /></label>
            <label className="field"><span>Contraseña</span><input required type="password" autoComplete="current-password" value={password} onChange={(e) => setPassword(e.target.value)} placeholder="Tu contraseña" /></label>
            <button className="btn btn-primary btn-login" type="submit" disabled={pending}>{pending ? <LoaderCircle size={17} className="spin" /> : null} Entrar al sistema <ArrowRight size={17} /></button>
          </form>
          <div className="login-footnote"><ShieldCheck size={17} /> Conexión protegida por tu sesión de Django.</div>
        </div>
        <div className="login-version">DIS Odontológico · Odontograma 1.0</div>
      </div>
    </div>
  )
}

function App() {
  const [user, setUser] = useState<AuthUser | null>(null)
  const [checking, setChecking] = useState(true)
  const [view, setView] = useState<View>('dashboard')
  const [clinics, setClinics] = useState<Clinic[]>([])
  const [clinicId, setClinicId] = useState('')
  const [branchId, setBranchId] = useState('')
  const [date, setDate] = useState(TODAY)
  const [agendaMode, setAgendaMode] = useState<AgendaMode>('week')
  const [agendaProfessionalFilter, setAgendaProfessionalFilter] = useState('')
  const [showCancelled, setShowCancelled] = useState(false)
  const [overview, setOverview] = useState<{ branchId: string; items: Booking[]; total: number } | null>(null)
  const [loadingOverview, setLoadingOverview] = useState(false)
  const [overviewError, setOverviewError] = useState('')
  const [overviewRevision, setOverviewRevision] = useState(0)
  const [patients, setPatients] = useState<Patient[]>([])
  const [patientTotal, setPatientTotal] = useState(0)
  const [professionals, setProfessionals] = useState<Professional[]>([])
  const [selectedProfessional, setSelectedProfessional] = useState('')
  const [bookings, setBookings] = useState<Booking[]>([])
  const [bookingTotal, setBookingTotal] = useState(0)
  const [slots, setSlots] = useState<Availability | null>(null)
  const [loadingData, setLoadingData] = useState(false)
  const [loadingSlots, setLoadingSlots] = useState(false)
  const [workspaceError, setWorkspaceError] = useState('')
  const [toast, setToast] = useState<Toast | null>(null)
  const [bookingForm, setBookingForm] = useState<BookingForm | null>(null)
  const [patientForm, setPatientForm] = useState<Patient | 'new' | null>(null)
  const [detail, setDetail] = useState<Booking | null>(null)
  const [history, setHistory] = useState<BookingStatusEvent[]>([])
  const [historyError, setHistoryError] = useState('')
  const [busyAction, setBusyAction] = useState(false)
  const [search, setSearch] = useState('')
  const [sidebarOpen, setSidebarOpen] = useState(false)
  const [clinicalPatientId, setClinicalPatientId] = useState('')
  const [healthy, setHealthy] = useState<boolean | null>(null)

  const clinic = useMemo(() => clinics.find((c) => c.id === clinicId), [clinics, clinicId])
  const branch = useMemo(() => clinic?.branches.find((b) => b.id === branchId), [clinic, branchId])
  const branchName = branch?.name ?? 'Sin sucursal seleccionada'

  useEffect(() => {
    let ignore = false
    setHistory([])
    setHistoryError('')
    if (detail) {
      api.bookingHistory(detail.id)
        .then((items) => { if (!ignore) setHistory(items) })
        .catch((error: unknown) => { if (!ignore) setHistoryError(error instanceof Error ? error.message : 'No se pudo cargar la bitácora.') })
    }
    return () => { ignore = true }
  }, [detail?.id])

  useEffect(() => {
    let ignore = false
    api.me().then((data) => { if (!ignore) setUser(data) })
      .catch(() => { if (!ignore) setUser(null) })
      .finally(() => { if (!ignore) setChecking(false) })
    api.health().then((health) => { if (!ignore) setHealthy(health.status === 'ok' || health.service === 'ok') }).catch(() => { if (!ignore) setHealthy(false) })
    return () => { ignore = true }
  }, [])

  useEffect(() => {
    let ignore = false
    if (!user) return
    api.organizations().then((data) => {
      if (ignore) return
      setClinics(data)
      setClinicId((previous) => data.some((c) => c.id === previous) ? previous : data[0]?.id || '')
    }).catch((error: unknown) => { if (!ignore) setWorkspaceError(error instanceof Error ? error.message : 'No se pudieron cargar las clínicas.') })
    return () => { ignore = true }
  }, [user])

  useEffect(() => {
    setBranchId((previous) => clinic?.branches.some((item) => item.id === previous) ? previous : clinic?.branches[0]?.id || '')
  }, [clinic])

  const reloadOrganizations = useCallback(async () => {
    const data = await api.organizations()
    setClinics(data)
    setClinicId((previous) => data.some((c) => c.id === previous) ? previous : data[0]?.id || '')
  }, [])

  const loadDirectory = useCallback(async () => {
    if (!branchId) return
    const [people, doctors] = await Promise.all([api.patients(branchId), api.professionals(branchId)])
    setPatients(people.items)
    setPatientTotal(people.total)
    setProfessionals(doctors)
    setSelectedProfessional((previous) => doctors.some((p) => p.id === previous) ? previous : doctors[0]?.id || '')
  }, [branchId])

  const loadBookings = useCallback(async () => {
    if (!branchId) return
    const result = await api.bookings(branchId, date)
    setBookings(result.items)
    setBookingTotal(result.total)
  }, [branchId, date])

  useEffect(() => {
    let ignore = false
    setPatients([]); setPatientTotal(0); setProfessionals([]); setBookings([]); setBookingTotal(0); setSlots(null)
    setAgendaProfessionalFilter('')
    if (!user || !branchId) return
    setLoadingData(true)
    setWorkspaceError('')
    Promise.all([api.patients(branchId), api.professionals(branchId)]).then(([people, doctors]) => {
      if (ignore) return
      setPatients(people.items); setPatientTotal(people.total)
      setProfessionals(doctors)
      setSelectedProfessional((previous) => doctors.some((p) => p.id === previous) ? previous : doctors[0]?.id || '')
    }).catch((error: unknown) => { if (!ignore) setWorkspaceError(error instanceof Error ? error.message : 'No se pudo cargar la sucursal.') })
      .finally(() => { if (!ignore) setLoadingData(false) })
    return () => { ignore = true }
  }, [user, branchId])

  useEffect(() => {
    let ignore = false
    // En Semana/Mes/Listado se usa el resumen paginado en caché.
    // No repetir GET de una fecha cada vez que el usuario navega por meses.
    if (!user || !branchId || view === 'patients' || (view === 'agenda' && agendaMode !== 'day')) return
    setLoadingData(true)
    api.bookings(branchId, date).then((response) => {
      if (ignore) return
      setBookings(response.items); setBookingTotal(response.total)
    }).catch((error: unknown) => { if (!ignore) setWorkspaceError(error instanceof Error ? error.message : 'No se pudo consultar la agenda.') })
      .finally(() => { if (!ignore) setLoadingData(false) })
    return () => { ignore = true }
  }, [user, branchId, date, view, agendaMode])

  // Las vistas semana/mes/listado aprovechan el filtro por sucursal del backend.
  // Un solo fetch paginado queda en caché al cambiar de vista o fecha.
  useEffect(() => {
    let ignore = false
    if (!user || !branchId || view !== 'agenda' || agendaMode === 'day') return
    if (overview?.branchId === branchId) return
    setLoadingOverview(true)
    setOverviewError('')
    api.allBookings(branchId)
      .then((data) => { if (!ignore) setOverview({ branchId, ...data }) })
      .catch((error: unknown) => { if (!ignore) setOverviewError(error instanceof Error ? error.message : 'No fue posible cargar las reservas del período.') })
      .finally(() => { if (!ignore) setLoadingOverview(false) })
    return () => { ignore = true }
  }, [user, branchId, view, agendaMode, overview?.branchId, overviewRevision])

  useEffect(() => {
    let ignore = false
    setSlots(null)
    if (!branchId || !selectedProfessional || !date || view !== 'agenda' || agendaMode !== 'day') return
    setLoadingSlots(true)
    api.availability(branchId, selectedProfessional, date, 30).then((result) => { if (!ignore) setSlots(result) })
      .catch(() => { if (!ignore) setSlots(null) })
      .finally(() => { if (!ignore) setLoadingSlots(false) })
    return () => { ignore = true }
  }, [branchId, selectedProfessional, date, bookingTotal, view, agendaMode])

  function showToast(message: string, kind: Toast['kind'] = 'success') { setToast({ message, kind }) }

  async function refreshAll() {
    try {
      setWorkspaceError('')
      setOverviewError('')
      const tasks: Promise<unknown>[] = [loadDirectory()]
      if (view === 'dashboard' || view === 'flow' || (view === 'agenda' && agendaMode === 'day')) tasks.push(loadBookings())
      // Después de cada cambio, invalidamos explícitamente la caché de la sucursal.
      if (branchId && (overview?.branchId === branchId || (view === 'agenda' && agendaMode !== 'day'))) {
        tasks.push(api.allBookings(branchId).then((data) => setOverview({ branchId, ...data })))
      }
      if (branchId && selectedProfessional && view === 'agenda' && agendaMode === 'day') {
        tasks.push(api.availability(branchId, selectedProfessional, date, 30).then(setSlots))
      }
      await Promise.all(tasks)
    } catch (error) {
      showToast(error instanceof Error ? error.message : 'Error al actualizar.', 'error')
    }
  }

  function moveAgenda(direction: -1 | 1) {
    if (agendaMode === 'month') setDate((value) => addMonths(value, direction))
    else if (agendaMode === 'week') setDate((value) => addDays(value, 7 * direction))
    else setDate((value) => addDays(value, direction))
  }

  function selectAgendaDay(day: string) {
    setDate(day)
    setAgendaMode('day')
  }

  async function afterBookingSaved() {
    setBookingForm(null)
    setDetail(null)
    showToast('La reserva fue guardada correctamente.')
    await refreshAll()
  }

  async function afterPatientSaved() {
    setPatientForm(null)
    showToast('Los datos del paciente se guardaron correctamente.')
    await refreshAll()
  }

  async function bookingAction(action: 'confirm' | 'cancel', booking: Booking) {
    if (action === 'cancel' && !window.confirm(`¿Cancelar la cita de ${booking.patient_name}?`)) return
    setBusyAction(true)
    try {
      if (action === 'confirm') await api.confirmBooking(booking.id)
      else await api.cancelBooking(booking.id, 'Cancelada desde la agenda')
      setDetail(null)
      showToast(action === 'confirm' ? 'Cita confirmada correctamente.' : 'Cita cancelada. El horario fue liberado.')
      await refreshAll()
    } catch (error) {
      showToast(error instanceof Error ? error.message : 'No se pudo actualizar la cita.', 'error')
    } finally { setBusyAction(false) }
  }

  async function flowAction(booking: Booking, target: FlowTarget) {
    if (busyAction) return
    setBusyAction(true)
    try {
      await api.transitionBooking(booking.id, target)
      setDetail(null)
      showToast(`Atención actualizada: ${BOOKING_STATUS_LABELS[target]}.`)
      await refreshAll()
    } catch (error) {
      showToast(error instanceof Error ? error.message : 'No fue posible cambiar el estado de atención.', 'error')
    } finally { setBusyAction(false) }
  }

  async function handleLogout() {
    try {
      await api.logout()
      setUser(null); setClinics([]); setBranchId(''); setClinicId(''); setPatients([]); setBookings([]); setOverview(null); setView('dashboard'); setClinicalPatientId('')
    } catch (error) { showToast(error instanceof Error ? error.message : 'No se pudo cerrar la sesión.', 'error') }
  }

  if (checking) return <div className="initial-loader"><HeartPulse size={33} /><LoaderCircle size={22} className="spin" /><span>Conectando con DIS Odontológico…</span></div>
  if (!user) return <Login onLogin={setUser} />

  const activeBookings = bookings.filter((b) => b.status !== 'CANCELLED')
  const countConfirmed = activeBookings.filter((b) => b.status === 'CONFIRMED').length
  const countScheduled = activeBookings.filter((b) => b.status === 'SCHEDULED').length
  const firstName = user.first_name || user.username
  const doctorBookings = activeBookings.filter((b) => b.professional === selectedProfessional)
  const q = search.trim().toLocaleLowerCase('es-CL')
  const filteredPatients = patients.filter((p) => `${p.full_name} ${p.document_number} ${p.email} ${p.phone}`.toLocaleLowerCase('es-CL').includes(q))
  const currentRole = clinic?.roles?.map((r) => r.name).join(' · ') || (user.is_superuser ? 'Administrador global' : 'Personal clínico')
  const roleCodes = new Set(clinic?.roles?.map((role) => role.code) || [])
  const isAdmin = user.is_superuser || roleCodes.has('ADMIN')
  const isClinician = user.is_superuser || roleCodes.has('DENTIST')
  const flowRoles = {
    reception: isAdmin || roleCodes.has('RECEPTION'),
    clinical: isAdmin || roleCodes.has('DENTIST'),
  }

  const headerTitle = view === 'dashboard' ? 'Panel principal' : view === 'agenda' ? 'Agenda clínica' : view === 'flow' ? 'Atenciones del día' : view === 'schedules' ? 'Horarios profesionales' : view === 'my-schedule' ? 'Mi jornada' : view === 'administration' ? 'Administración' : view === 'cash' ? 'Caja y pagos' : view === 'clinical' ? 'Ficha clínica' : 'Pacientes'
  const headerSubtitle = view === 'dashboard' ? 'Vista general de tu centro de atención' : view === 'agenda' ? 'Organiza las citas de tu equipo' : view === 'flow' ? 'Recepción, espera y atención clínica' : view === 'schedules' ? 'Jornadas, descansos y excepciones del equipo' : view === 'my-schedule' ? 'Horarios configurados por administración' : view === 'administration' ? 'Usuarios, clínicas, sucursales y permisos' : view === 'cash' ? 'Cobros, saldos, arqueos y movimientos' : view === 'clinical' ? 'Antecedentes, evoluciones y odontograma' : 'Directorio de pacientes'

  return (
    <div className="app-shell">
      {sidebarOpen && <div className="sidebar-shade" onClick={() => setSidebarOpen(false)} />}
      <aside className={`sidebar ${sidebarOpen ? 'sidebar-open' : ''}`}>
        <div className="sidebar-brand"><div className="brand-mark"><HeartPulse size={25} /></div><div className="brand-text"><strong>DIS<span> Odontológico</span></strong><small>Gestión clínica</small></div></div>
        <div className="sidebar-middle">
          <div className="sidebar-group-label">ESPACIO DE TRABAJO</div>
          <nav aria-label="Navegación principal" className="nav-list">
            {navItems.filter(({id}) => (id !== 'schedules' || isAdmin) && (id !== 'my-schedule' || roleCodes.has('DENTIST')) && (id !== 'administration' || isAdmin) && (id !== 'clinical' || isClinician) && (id !== 'cash' || flowRoles.reception)).map(({ id, label, icon: Icon }) => <button key={id} type="button" className={`nav-link ${view === id ? 'nav-active' : ''}`} onClick={() => { setView(id); setSidebarOpen(false) }}><Icon size={19} strokeWidth={1.9} /><span>{label}</span>{view === id && <span className="nav-indicator" />}</button>)}
          </nav>
          <div className="sidebar-group-label sidebar-group-spaced">PRÓXIMAMENTE</div>
          <div className="nav-list">
            {nextItems.map(({ label, icon: Icon }) => <div className="nav-link nav-disabled" key={label} title="Disponible en una próxima etapa"><Icon size={19} strokeWidth={1.8} /><span>{label}</span><span className="nav-mini-dot" /></div>)}
          </div>
        </div>
        <div className="sidebar-footer">
          <div className="sidebar-help"><div className="sidebar-help-icon"><Stethoscope size={21} /></div><strong>Tu consulta, más simple.</strong><p>Una plataforma diseñada para acompañar tu atención.</p></div>
          <div className="sidebar-account"><Avatar name={`${user.first_name || user.username} ${user.last_name || ''}`} /><div className="sidebar-account-text"><strong>{`${user.first_name || ''} ${user.last_name || ''}`.trim() || user.username}</strong><span>{user.username}</span></div><button type="button" title="Cerrar sesión" aria-label="Cerrar sesión" onClick={() => { void handleLogout() }}><LogOut size={17} /></button></div>
        </div>
      </aside>

      <div className="main-column">
        <header className="topbar">
          <div className="topbar-left"><button className="icon-button mobile-menu" type="button" title="Abrir menú" onClick={() => setSidebarOpen(true)}><Menu size={23} /></button><div><div className="breadcrumb">MI ESPACIO <ChevronRight size={12} /> {headerTitle.toUpperCase()}</div><h1>{headerTitle}</h1><p>{headerSubtitle}</p></div></div>
          <div className="topbar-actions"><span className="api-indicator"><span className={`live-dot ${healthy ? 'live-ok' : ''}`} />{healthy === null ? 'Verificando API' : healthy ? 'Sistema conectado' : 'API sin conexión'}</span><button className="icon-button topbar-round" type="button" title="Actualizar información" aria-label="Actualizar" onClick={() => { void refreshAll() }}><RefreshCcw size={19} /></button><div className="header-avatar" title={`${user.first_name} ${user.last_name}`}><Avatar name={`${user.first_name || user.username} ${user.last_name || ''}`} /></div></div>
        </header>

        <main className="content">
          {workspaceError && <div className="form-error workspace-alert" role="alert"><AlertCircle size={18} />{workspaceError}<button type="button" className="text-link" onClick={() => { void refreshAll() }}>Reintentar</button></div>}
          <div className="work-context">
            <div className="context-title"><Building2 size={17} /><span>Centro de atención</span></div>
            <div className="context-selects">
              <label className="context-select"><span>Clínica</span><select aria-label="Clínica" value={clinicId} onChange={(e) => setClinicId(e.target.value)}>{clinics.map((item) => <option key={item.id} value={item.id}>{item.name}</option>)}</select><ChevronDown size={15} /></label>
              <label className="context-select"><span>Sucursal</span><select aria-label="Sucursal" value={branchId} onChange={(e) => setBranchId(e.target.value)}>{(clinic?.branches || []).map((item) => <option key={item.id} value={item.id}>{item.name}</option>)}</select><ChevronDown size={15} /></label>
            </div>
            <div className="context-role"><ShieldCheck size={15} />{currentRole}</div>
          </div>

          {!clinics.length && !(view === 'administration' && isAdmin) ? <div className="surface no-branch"><Building2 size={30} /><h2>No hay clínicas asignadas</h2><p>Tu cuenta no tiene organizaciones disponibles. Un administrador debe asociarte a una clínica activa.</p></div> : !branch && !(view === 'administration' && isAdmin) ? <div className="surface no-branch"><MapPin size={30} /><h2>Sin sucursales disponibles</h2><p>Selecciona una clínica con sucursales habilitadas.</p></div> : (
            <>
              {view === 'dashboard' && <>
                <div className="hero-dashboard"><div className="hero-motif"><Activity size={160} strokeWidth={0.55} /></div><div className="hero-info"><div className="hero-eyebrow"><span /> CENTRO CLÍNICO ACTIVO</div><h2>¡Hola, {firstName}! <span>👋</span></h2><p>Aquí tienes lo que está pasando en tu clínica. Una jornada bien organizada comienza aquí.</p><div className="hero-meta"><MapPin size={15} /> {branchName} <span>·</span> {dateChile(`${date}T12:00:00-03:00`)}</div></div><button type="button" className="hero-action" onClick={() => { setView('agenda'); setBookingForm({ date }) }}><Plus size={18} /> Nueva cita <ArrowRight size={17} /></button></div>
                <div className="section-row"><div><p className="eyebrow">TU JORNADA</p><h2 className="section-title">Resumen del día</h2></div><div className="dashboard-date"><input aria-label="Fecha del resumen" type="date" value={date} onChange={(e) => setDate(e.target.value)} /><CalendarDays size={16} /></div></div>
                <div className="stats-grid">
                  <StatCard icon={CalendarDays} label="Citas activas" count={activeBookings.length} caption="Para la fecha seleccionada" tone="indigo" />
                  <StatCard icon={CircleCheck} label="Confirmadas" count={countConfirmed} caption="Atenciones confirmadas" tone="mint" />
                  <StatCard icon={Clock3} label="Por confirmar" count={countScheduled} caption="Pendientes de confirmar" tone="amber" />
                  <StatCard icon={UsersRound} label="Pacientes" count={patientTotal} caption="Registrados en la sucursal" tone="sky" />
                </div>
                <div className="dashboard-bottom">
                  <section className="surface activity-section"><div className="surface-head"><div><p className="eyebrow">AGENDA EN VIVO</p><h3>Citas del día</h3></div><button className="simple-link" type="button" onClick={() => setView('agenda')}>Ver agenda <ArrowRight size={15} /></button></div>
                    {loadingData && !bookings.length ? <div className="loading-inline"><LoaderCircle className="spin" size={18} /> Cargando citas…</div> : activeBookings.length ? <div className="dashboard-appointments">{activeBookings.slice(0, 7).map((b) => <button className="appt-row" type="button" key={b.id} onClick={() => setDetail(b)}><div className="appt-time">{timeChile(b.start_at)}</div><Avatar name={b.patient_name} /><div className="appt-person"><strong>{b.patient_name}</strong><span>{b.professional_name}</span></div><StatusPill booking={b} /><ChevronRight className="appt-chevron" size={17} /></button>)}</div> : <MiniEmpty icon={CalendarCheck} title="Sin citas para esta fecha" text="Puedes crear una nueva reserva desde Agenda clínica." />}
                  </section>
                  <section className="surface quick-section"><div className="surface-head"><div><p className="eyebrow">ACCESOS RÁPIDOS</p><h3>¿Qué hacemos hoy?</h3></div></div><div className="quick-actions">
                    <button type="button" onClick={() => setBookingForm({ date })}><span className="quick-icon purple"><CalendarClock size={21} /></span><span><strong>Agendar una cita</strong><small>Buscar disponibilidad</small></span><ChevronRight size={17} /></button>
                    <button type="button" onClick={() => setPatientForm('new')}><span className="quick-icon green"><UserRound size={21} /></span><span><strong>Registrar paciente</strong><small>Crear ficha administrativa</small></span><ChevronRight size={17} /></button>
                    <button type="button" onClick={() => setView('flow')}><span className="quick-icon blue"><ClipboardCheck size={21} /></span><span><strong>Gestionar atenciones</strong><small>Recepción y sala de espera</small></span><ChevronRight size={17} /></button>
                  </div><div className="quick-tip"><CircleHelp size={17} /><span>Las citas y pacientes se consultan en tiempo real desde Django.</span></div></section>
                </div>
              </>}

              {view === 'agenda' && <>
                <div className="page-heading"><div><p className="eyebrow">ORGANIZACIÓN DE CITAS</p><h2>Tu agenda, de un vistazo.</h2><p>Gestiona citas por día, semana o mes con la información real de Django.</p></div><button className="btn btn-primary" type="button" onClick={() => setBookingForm({ date, professional: agendaProfessionalFilter || selectedProfessional })}><Plus size={17} /> Nueva reserva</button></div>
                <section className="surface agenda-main agenda-modern">
                  <div className="agenda-topline">
                    <div className="agenda-month"><CalendarDays size={19} /><strong>{agendaMode === 'list' ? 'Todas las reservas' : new Intl.DateTimeFormat('es-CL', { month: 'long', year: 'numeric' }).format(dateObject(date))}</strong></div>
                    <div className="agenda-nav">
                      <button type="button" className="btn btn-secondary btn-small" onClick={() => setDate(TODAY)}>Hoy</button>
                      {agendaMode !== 'list' && <>
                        <button className="icon-button" type="button" aria-label="Período anterior" title="Período anterior" onClick={() => moveAgenda(-1)}><ChevronLeft size={19} /></button>
                        <button className="icon-button" type="button" aria-label="Período siguiente" title="Período siguiente" onClick={() => moveAgenda(1)}><ChevronRight size={19} /></button>
                      </>}
                      <input type="date" aria-label="Seleccionar fecha de la agenda" value={date} onChange={(e) => { if (e.target.value) setDate(e.target.value) }} />
                    </div>
                  </div>
                  <div className="agenda-modern-toolbar">
                    <div className="agenda-view-switch" role="group" aria-label="Cambiar vista de agenda">
                      {([{ id: 'day', label: 'Día' }, { id: 'week', label: 'Semana' }, { id: 'month', label: 'Mes' }, { id: 'list', label: 'Listado' }] as const).map((item) =>
                        <button key={item.id} type="button" aria-pressed={agendaMode === item.id} className={agendaMode === item.id ? 'is-active' : ''} onClick={() => setAgendaMode(item.id)}>{item.id === 'list' && <List size={15} />}{item.label}</button>
                      )}
                    </div>
                    <div className="agenda-modern-filters">
                      {agendaMode !== 'day' && <label className="agenda-prof-filter"><Stethoscope size={15} /><select aria-label="Filtrar profesional" value={agendaProfessionalFilter} onChange={(e) => setAgendaProfessionalFilter(e.target.value)}><option value="">Todos los profesionales</option>{professionals.map((p) => <option value={p.id} key={p.id}>{api.professionalName(p)}</option>)}</select><ChevronDown size={15} /></label>}
                      <label className="agenda-cancelled-toggle"><input type="checkbox" checked={showCancelled} onChange={(e) => setShowCancelled(e.target.checked)} /><span>Mostrar canceladas</span></label>
                    </div>
                  </div>
                  {agendaMode === 'day' ? <>
                    <div className="week-strip">{weekDates(date).map((item) => { const d = dateObject(item); return <button type="button" className={`week-day ${item === date ? 'week-selected' : ''} ${item === TODAY ? 'week-today' : ''}`} key={item} onClick={() => setDate(item)}><span>{new Intl.DateTimeFormat('es-CL', { weekday: 'short' }).format(d).replace('.', '')}</span><strong>{d.getDate()}</strong><i /></button> })}</div>
                    <div className="agenda-workspace">
                      <div className="timeline-column"><div className="timeline-header"><div><p className="eyebrow">{fullDate(date)}</p><h3>Calendario de atención</h3></div><select value={selectedProfessional} aria-label="Seleccionar profesional" onChange={(e) => setSelectedProfessional(e.target.value)}>{professionals.length ? professionals.map((p) => <option key={p.id} value={p.id}>{api.professionalName(p)}</option>) : <option value="">Sin profesionales asignados</option>}</select></div>
                        {selectedProfessional ? <DayTimeline bookings={doctorBookings} slots={slots?.slots || []} onBooking={setDetail} onEmptySlot={(slot) => setBookingForm({ date, professional: selectedProfessional, slot })} /> : <MiniEmpty icon={Stethoscope} title="Sin profesionales" text="Asocia odontólogos a esta sucursal para visualizar su agenda." />}
                      </div>
                      <div className="agenda-right"><div className="right-section-head"><div><p className="eyebrow">DISPONIBILIDAD</p><h3>Horas libres</h3></div><span className="right-count">{slots?.total_slots ?? '—'}</span></div><p className="right-subtitle">Bloques de 30 minutos para el profesional seleccionado.</p>
                        <div className="right-slots">{loadingSlots ? <div className="loading-inline"><LoaderCircle size={17} className="spin" /> Cargando…</div> : slots?.slots.length ? slots.slots.slice(0, 24).map((slot) => <button className="available-time" type="button" key={slot.start_at} onClick={() => setBookingForm({ date, professional: selectedProfessional, slot })}><Clock3 size={15} /><span>{slot.start_time} — {slot.end_time}</span><Plus size={15} /></button>) : <MiniEmpty icon={Clock3} title="Sin bloques disponibles" text="Prueba otra fecha o revisa los horarios del profesional." />}</div>
                        <div className="right-footer"><CheckCircle2 size={16} /><span>Los horarios ocupados se excluyen automáticamente.</span></div>
                      </div>
                    </div>
                  </> : <>
                    {overviewError && <div className="form-error agenda-overview-error"><AlertCircle size={17} />{overviewError}<button type="button" className="text-link" onClick={() => { setOverview(null); setOverviewError(''); setOverviewRevision((value) => value + 1) }}>Reintentar</button></div>}
                    <AgendaViews mode={agendaMode} date={date} bookings={overview?.branchId === branchId ? overview.items : []} loading={loadingOverview || (!overviewError && overview?.branchId !== branchId)} professionalFilter={agendaProfessionalFilter} showCancelled={showCancelled} onSelectDate={selectAgendaDay} onOpenBooking={setDetail} onCreateBooking={(chosenDate) => setBookingForm({ date: chosenDate, professional: agendaProfessionalFilter || selectedProfessional })} />
                  </>}
                </section>
                {agendaMode === 'day' && <section className="surface daily-list"><div className="surface-head"><div><p className="eyebrow">CITAS DEL DÍA</p><h3>Reservas de la sucursal</h3></div><span className="muted-count">{bookingTotal} registros</span></div>
                  {(showCancelled ? bookings : activeBookings).length ? <div className="table-scroll"><table className="data-table"><thead><tr><th>Horario</th><th>Paciente</th><th>Profesional</th><th>Estado</th><th></th></tr></thead><tbody>{(showCancelled ? bookings : activeBookings).map((b) => <tr key={b.id}><td className="td-time">{timeChile(b.start_at)} – {timeChile(b.end_at)}</td><td><div className="table-person"><Avatar name={b.patient_name} /><strong>{b.patient_name}</strong></div></td><td>{b.professional_name}</td><td><StatusPill booking={b} /></td><td><button className="icon-button" title="Ver cita" onClick={() => setDetail(b)}><MoreHorizontal size={20} /></button></td></tr>)}</tbody></table></div> : <MiniEmpty icon={CalendarClock} title="Sin reservas para este día" text="Las reservas aparecerán aquí al registrarlas." />}</section>}
              </>}

              {view === 'flow' && <FlowBoard
                date={date} setDate={setDate} bookings={bookings} professionals={professionals}
                loading={loadingData} busy={busyAction} roles={flowRoles}
                onOpen={setDetail} onTransition={(booking, target) => { void flowAction(booking, target) }}
                onRefresh={() => { void refreshAll() }}
              />}

              {view === 'my-schedule' && branchId && roleCodes.has('DENTIST') && <MyScheduleViewer branchId={branchId} branchName={branchName}/>}
              {view === 'cash' && flowRoles.reception && branchId && <CashWorkspace key={branchId} branchId={branchId} branchName={branchName} isAdmin={isAdmin} />}
              {view === 'administration' && isAdmin && <AdministrationWorkspace organizationId={clinicId} isSuperuser={user.is_superuser} onReloadClinics={reloadOrganizations} />}
              {view === 'schedules' && isAdmin && <ScheduleManager
                branchId={branchId} branchName={branchName} professionals={professionals}
                onUpdated={() => { setSlots(null); setOverview(null); setOverviewRevision((n) => n + 1) }}
              />}

              {view === 'clinical' && isClinician && <ClinicalWorkspace key={branchId} branchId={branchId} branchName={branchName} initialPatientId={clinicalPatientId} />}
              {view === 'clinical' && !isClinician && <div className="surface no-branch"><ShieldCheck size={28}/><h2>Acceso clínico restringido</h2><p>Solo los odontólogos autorizados pueden ingresar a las fichas clínicas.</p></div>}

              {view === 'patients' && <>
                <div className="page-heading"><div><p className="eyebrow">DIRECTORIO CLÍNICO</p><h2>Personas primero.</h2><p>Consulta y actualiza la información administrativa de tus pacientes.</p></div><button type="button" className="btn btn-primary" onClick={() => setPatientForm('new')}><Plus size={18} /> Nuevo paciente</button></div>
                <section className="surface patients-surface"><div className="patients-header"><div><h3>Pacientes registrados <span>{patientTotal}</span></h3><p>Pacientes asociados a {branchName}</p></div><div className="search-input"><Search size={18} /><input type="search" aria-label="Buscar pacientes" value={search} onChange={(e) => setSearch(e.target.value)} placeholder="Buscar por nombre, RUT o correo…" /></div></div>
                  {loadingData && !patients.length ? <div className="loading-inline"><LoaderCircle className="spin" size={18} /> Cargando pacientes…</div> : filteredPatients.length ? <div className="table-scroll"><table className="data-table patients-table"><thead><tr><th>Paciente</th><th>Documento</th><th>Contacto</th><th>Estado</th><th></th></tr></thead><tbody>{filteredPatients.map((p) => <tr key={p.id}><td><div className="table-person"><Avatar name={p.full_name} /><div><strong>{p.full_name}</strong><small>{p.email || 'Sin correo registrado'}</small></div></div></td><td>{p.document_type === 'NONE' ? 'Sin documento' : p.document_number || '—'}</td><td>{p.phone || 'No informado'}</td><td><span className={`status-pill ${p.is_active ? 'status-confirmed' : 'status-cancelled'}`}><span className="status-bullet" />{p.is_active ? 'Activo' : 'Inactivo'}</span></td><td><button className="btn btn-secondary btn-small" type="button" onClick={() => setPatientForm(p)}>Editar</button>{isClinician && <button className="btn btn-secondary btn-small" type="button" onClick={() => { setClinicalPatientId(p.id); setView('clinical') }}>Ficha clínica</button>}</td></tr>)}</tbody></table></div> : <MiniEmpty icon={UsersRound} title={search ? 'No se encontraron coincidencias' : 'No hay pacientes registrados'} text={search ? 'Prueba otro nombre o documento.' : 'Comienza creando la primera ficha administrativa.'} />}</section>
              </>}
            </>
          )}
          <footer className="main-footer"><span>© DIS Odontológico · Interfaz clínica</span><span>Odontograma 1.0 · React + Django REST API <span className="footer-dot">•</span> Datos en vivo</span></footer>
        </main>
      </div>

      {toast && <div className={`toast toast-${toast.kind}`} role="status"><span>{toast.kind === 'success' ? <CheckCircle2 size={19} /> : <AlertCircle size={19} />}</span><p>{toast.message}</p><button type="button" aria-label="Cerrar aviso" onClick={() => setToast(null)}><X size={16} /></button></div>}

      {bookingForm && branch && <BookingModal branch={branch} professionals={professionals} patients={patients} booking={bookingForm.booking} initialDate={bookingForm.date} initialProfessional={bookingForm.professional} initialSlot={bookingForm.slot} onClose={() => setBookingForm(null)} onSaved={afterBookingSaved} />}
      {patientForm && branch && clinic && <PatientModal patient={patientForm === 'new' ? undefined : patientForm} organizationId={clinic.id} branch={branch} onClose={() => setPatientForm(null)} onSaved={afterPatientSaved} />}
      {detail && <Modal title="Detalle de la cita" eyebrow="Reserva odontológica" onClose={() => setDetail(null)}>
        <div className="booking-detail">
          <div className="booking-detail-person"><Avatar name={detail.patient_name} size="large" /><div><strong>{detail.patient_name}</strong><span><StatusPill booking={detail} /></span></div></div>
          <DetailLine icon={Clock3} label="Horario" value={`${dateChile(detail.start_at)} · ${timeChile(detail.start_at)}–${timeChile(detail.end_at)}`} />
          <DetailLine icon={Stethoscope} label="Profesional" value={detail.professional_name} />
          <DetailLine icon={MapPin} label="Sucursal" value={detail.branch_name} />
          {detail.administrative_note && <DetailLine icon={ClipboardList} label="Nota administrativa" value={detail.administrative_note} />}
          {detail.status === 'CANCELLED' && detail.cancellation_reason && <DetailLine icon={ArrowDownLeft} label="Motivo de cancelación" value={detail.cancellation_reason} />}
          <div className="flow-history"><h4><History size={17} /> Historial de movimientos</h4>
            {historyError ? <small className="flow-history-error">{historyError}</small> : !history.length ? <small>Cargando movimientos o sin registros previos.</small> :
              <div className="flow-history-events">{history.map((event) => <div key={event.id} className="flow-history-event"><span className="flow-history-dot" /><div><strong>{BOOKING_STATUS_LABELS[event.to_status] || event.to_status}</strong><small>{dateChile(event.created_at)} · {timeChile(event.created_at)} · {event.changed_by_username}</small></div></div>)}</div>}
          </div>
        </div>
        {isClinician && <button className="btn btn-secondary" type="button" onClick={() => { setClinicalPatientId(detail.patient); setDetail(null); setView('clinical') }}><FileHeart size={17}/> Abrir ficha clínica</button>}
        <div className="modal-actions detail-actions">
          <button className="btn btn-secondary" type="button" onClick={() => setDetail(null)}>Cerrar</button>
          {flowRoles.reception && (detail.status === 'SCHEDULED' || detail.status === 'CONFIRMED' || detail.status === 'ARRIVED' || detail.status === 'WAITING') && <>
            <button className="btn btn-danger-subtle" type="button" disabled={busyAction} onClick={() => { void bookingAction('cancel', detail) }}>Cancelar cita</button>
            {(detail.status === 'SCHEDULED' || detail.status === 'CONFIRMED') && <button className="btn btn-secondary" type="button" onClick={() => { setBookingForm({ booking: detail, date: detail.start_at.slice(0, 10) }); setDetail(null) }}>Reprogramar</button>}
            {detail.status === 'SCHEDULED' && <button className="btn btn-primary" type="button" disabled={busyAction} onClick={() => { void bookingAction('confirm', detail) }}><CheckCircle2 size={17} /> Confirmar</button>}
          </>}
          {availableFlowActions(detail, flowRoles).map((action) => <button key={action.target} className={`btn ${action.target === 'NO_SHOW' ? 'btn-danger-subtle' : 'btn-primary'}`} type="button" disabled={busyAction} onClick={() => {
            if (action.target === 'NO_SHOW' && !window.confirm(`¿Marcar como ausente a ${detail.patient_name}?`)) return
            void flowAction(detail, action.target)
          }}>{action.label}</button>)}
        </div>
      </Modal>}
    </div>
  )
}

function DetailLine({ icon: Icon, label, value }: { icon: LucideIcon; label: string; value: string }) {
  return <div className="detail-line"><div><Icon size={17} /></div><span><small>{label}</small><strong>{value}</strong></span></div>
}

function StatCard({ icon: Icon, label, count, caption, tone }: { icon: LucideIcon; label: string; count: number; caption: string; tone: string }) {
  return <div className="stat-card"><div className={`stat-icon tone-${tone}`}><Icon size={21} strokeWidth={2} /></div><span className="stat-label">{label}</span><strong className="stat-number">{count}</strong><small>{caption}</small><span className="stat-motif"><Icon size={75} strokeWidth={1.1} /></span></div>
}

function DayTimeline({ bookings, slots, onBooking, onEmptySlot }: { bookings: Booking[]; slots: Slot[]; onBooking: (booking: Booking) => void; onEmptySlot: (slot: Slot) => void }) {
  const heights = 79
  const toMinutes = (time: string) => { const [hour, minute] = time.split(':').map(Number); return hour * 60 + minute }
  const starts = [...bookings.map((b) => toMinutes(timeChile(b.start_at))), ...slots.map((s) => toMinutes(s.start_time))]
  const ends = [...bookings.map((b) => toMinutes(timeChile(b.end_at))), ...slots.map((s) => toMinutes(s.end_time))]
  const startHour = starts.length ? Math.min(8, Math.floor(Math.min(...starts) / 60)) : 8
  const endHour = ends.length ? Math.max(19, Math.ceil(Math.max(...ends) / 60)) : 19
  const hours = Array.from({ length: endHour - startHour + 1 }, (_, i) => startHour + i)
  const height = (endHour - startHour) * heights
  function top(start: string) { return (toMinutes(timeChile(start)) - startHour * 60) / 60 * heights }
  function slotTop(time: string) { return (toMinutes(time) - startHour * 60) / 60 * heights }
  function blockHeight(start: string, end: string) { return Math.max(39, (toMinutes(timeChile(end)) - toMinutes(timeChile(start))) / 60 * heights - 5) }

  return <div className="timeline-scroll"><div className="timeline-canvas" style={{ height: height + 24 }}>
    {hours.map((h) => <div key={h} className="time-rule" style={{ top: (h - startHour) * heights }}><span>{String(h).padStart(2, '0')}:00</span><div /></div>)}
    {slots.filter((_, i) => i % 2 === 0).map((slot) => <button type="button" key={slot.start_at} title={`Reservar ${slot.start_time}`} className="timeline-free" style={{ top: slotTop(slot.start_time), height: heights / 2 }} onClick={() => onEmptySlot(slot)}><Plus size={13} /><span>Reservar {slot.start_time}</span></button>)}
    {bookings.map((b) => <button type="button" key={b.id} className={`timeline-booking ${b.status === 'CONFIRMED' ? 'timeline-booking-confirmed' : ''}`} style={{ top: top(b.start_at), height: blockHeight(b.start_at, b.end_at) }} onClick={() => onBooking(b)} title={`Ver cita de ${b.patient_name}`}><div><strong>{timeChile(b.start_at)} · {b.patient_name}</strong><small>{b.status === 'CONFIRMED' ? 'Confirmada' : 'Agendada'} · {timeChile(b.end_at)}</small></div><ChevronRight size={16} /></button>)}
  </div></div>
}

export default App

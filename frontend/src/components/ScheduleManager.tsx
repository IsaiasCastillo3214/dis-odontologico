import { useCallback, useEffect, useMemo, useRef, useState, type FormEvent } from 'react'
import {
  CalendarDays, CalendarClock, Clock3, Coffee, Plus, Pencil, Trash2,
  LoaderCircle, CalendarOff, RefreshCcw, AlertCircle, CheckCircle2, ShieldCheck,
  Activity, Info, ChevronDown, CalendarRange,
} from 'lucide-react'
import type { Professional, ProfessionalBlock, ProfessionalSchedule, SchedulePayload, BlockPayload, BlockReasonChoice } from '../types'
import * as api from '../lib/api'
import { chileToday, dateChile, timeChile } from '../lib/format'
import Modal from './Modal'

const DAYS = ['Lunes', 'Martes', 'Miércoles', 'Jueves', 'Viernes', 'Sábado', 'Domingo']
const EMPTY_SCHEDULE = { weekday: 0, start_time: '09:00', end_time: '13:00', valid_from: chileToday(), valid_until: '' }
const EMPTY_BLOCK = { date: chileToday(), start_time: '13:00', end_time: '14:00', reason: '', notes: '' }
type ScheduleForm = typeof EMPTY_SCHEDULE & { id?: string }
type BlockForm = typeof EMPTY_BLOCK & { id?: string }
type Notice = { text: string; kind: 'success' | 'error' }

function hhmm(value: string) { return value.slice(0, 5) }
function minutes(value: string) { const [h, m] = value.split(':').map(Number); return 60 * h + m }
function itemDate(value: string) { return value.slice(0, 10) }
function weekDate(reference: string, weekday: number) {
  const selected = new Date(`${reference}T12:00:00`)
  selected.setDate(selected.getDate() - ((selected.getDay() + 6) % 7) + weekday)
  return `${selected.getFullYear()}-${String(selected.getMonth() + 1).padStart(2, '0')}-${String(selected.getDate()).padStart(2, '0')}`
}
function duration(start: string, end: string) { return Math.max(0, (minutes(end) - minutes(start)) / 60) }
function professionalLabel(p: Professional) { return api.professionalName(p) }

function textError(error: unknown): string {
  return error instanceof Error ? error.message : 'Ocurrió un error al guardar.'
}

export default function ScheduleManager({ branchId, branchName, professionals, onUpdated }: {
  branchId: string
  branchName: string
  professionals: Professional[]
  onUpdated: () => void
}) {
  const [professionalId, setProfessionalId] = useState('')
  const [schedules, setSchedules] = useState<ProfessionalSchedule[]>([])
  const [blocks, setBlocks] = useState<ProfessionalBlock[]>([])
  const [blockReasons, setBlockReasons] = useState<BlockReasonChoice[]>([])
  const [reasonsLoading, setReasonsLoading] = useState(false)
  const [loading, setLoading] = useState(false)
  const [saving, setSaving] = useState(false)
  const [notice, setNotice] = useState<Notice | null>(null)
  const [formError, setFormError] = useState('')
  const [scheduleForm, setScheduleForm] = useState<ScheduleForm | null>(null)
  const [blockForm, setBlockForm] = useState<BlockForm | null>(null)
  const [showInactive, setShowInactive] = useState(false)
  const [tab, setTab] = useState<'weekly' | 'blocks'>('weekly')
  const [previewDate, setPreviewDate] = useState(chileToday())
  const [previewDuration, setPreviewDuration] = useState(30)
  const [previewCount, setPreviewCount] = useState<number | null>(null)
  const [previewBusy, setPreviewBusy] = useState(false)
  const pendingRequest = useRef(0)

  // Las opciones se toman del campo reason de Django, nunca de un listado
  // hardcodeado con etiquetas en español que el modelo no pueda guardar.
  useEffect(() => {
    let active = true
    if (!branchId) { setBlockReasons([]); return }
    setBlockReasons([])
    setReasonsLoading(true)
    api.blockReasonChoices(branchId)
      .then((choices) => {
        if (!active) return
        setBlockReasons(choices)
        if (!choices.length) setNotice({
          kind: 'error', text: 'El backend no entregó motivos configurados para las excepciones.',
        })
      })
      .catch((error) => {
        if (active) setNotice({ kind: 'error', text: `No se pudieron cargar los motivos: ${textError(error)}` })
      })
      .finally(() => { if (active) setReasonsLoading(false) })
    return () => { active = false }
  }, [branchId])

  useEffect(() => {
    setProfessionalId((current) => professionals.some((p) => p.id === current) ? current : professionals[0]?.id || '')
  }, [professionals])
  useEffect(() => {
    setProfessionalId(professionals[0]?.id || '')
    setScheduleForm(null); setBlockForm(null); setNotice(null)
    setSchedules([]); setBlocks([]); setPreviewCount(null)
  }, [branchId]) // Cambio de sucursal: nunca conservar jornadas de otra clínica.

  const load = useCallback(async () => {
    if (!branchId || !professionalId) { setSchedules([]); setBlocks([]); return }
    const requestId = ++pendingRequest.current
    setLoading(true)
    try {
      const [week, exceptions] = await Promise.all([
        api.schedules(branchId, professionalId),
        api.blocks(branchId, professionalId),
      ])
      if (requestId === pendingRequest.current) { setSchedules(week); setBlocks(exceptions) }
    } catch (error) { if (requestId === pendingRequest.current) setNotice({ text: textError(error), kind: 'error' }) }
    finally { if (requestId === pendingRequest.current) setLoading(false) }
  }, [branchId, professionalId])

  useEffect(() => { void load(); setPreviewCount(null) }, [load])

  const visibleSchedules = useMemo(() => schedules.filter((row) => showInactive || row.is_active), [schedules, showInactive])
  const visibleBlocks = useMemo(() => blocks.filter((row) => showInactive || row.is_active), [blocks, showInactive])
  const active = useMemo(() => schedules.filter((row) => row.is_active), [schedules])
  const weeklyActive = active.filter((row) => {
    const day = weekDate(previewDate, row.weekday)
    return row.valid_from <= day && (!row.valid_until || day <= row.valid_until)
  })
  const totalHours = weeklyActive.reduce((acc, row) => acc + duration(row.start_time, row.end_time), 0)
  const weekdays = new Set(weeklyActive.map((row) => row.weekday)).size
  const activeBlocks = blocks.filter((row) => row.is_active).length
  const selectedName = professionalLabel(professionals.find((p) => p.id === professionalId) || { id: 'sin-profesional', full_name: 'Profesional' })
  const reasonLabel = (value: string) => blockReasons.find((option) => option.value === value)?.label || value

  function changeProfessional(next: string) {
    setProfessionalId(next); setNotice(null); setPreviewCount(null)
  }

  async function submitSchedule(event: FormEvent) {
    event.preventDefault()
    if (!scheduleForm || !professionalId) return
    if (scheduleForm.start_time >= scheduleForm.end_time) {
      setFormError('La hora de término debe ser posterior a la hora de inicio.'); return
    }
    if (scheduleForm.valid_until && scheduleForm.valid_until < scheduleForm.valid_from) {
      setFormError('La vigencia final debe ser posterior a la inicial.'); return
    }
    const payload: SchedulePayload = {
      branch: branchId, professional: professionalId,
      weekday: Number(scheduleForm.weekday), start_time: scheduleForm.start_time,
      end_time: scheduleForm.end_time, valid_from: scheduleForm.valid_from,
      valid_until: scheduleForm.valid_until || null, is_active: true,
    }
    setSaving(true)
    try {
      if (scheduleForm.id) await api.updateSchedule(scheduleForm.id, payload)
      else await api.createSchedule(payload)
      setNotice({ text: scheduleForm.id ? 'Jornada actualizada correctamente.' : 'Nueva jornada configurada.', kind: 'success' })
      setScheduleForm(null)
      await load()
      setPreviewCount(null)
      onUpdated()
    } catch (error) { setFormError(textError(error)) }
    finally { setSaving(false) }
  }

  async function deactivateSchedule(schedule: ProfessionalSchedule) {
    if (!window.confirm(`¿Desactivar la jornada del ${DAYS[schedule.weekday]} de ${hhmm(schedule.start_time)} a ${hhmm(schedule.end_time)}?\n\nLas reservas futuras deben conservar un horario válido.`)) return
    setSaving(true)
    try {
      await api.deactivateSchedule(schedule.id)
      setNotice({ text: 'Jornada desactivada.', kind: 'success' })
      await load(); setPreviewCount(null); onUpdated()
    } catch (error) { setNotice({ text: textError(error), kind: 'error' }) }
    finally { setSaving(false) }
  }

  async function submitBlock(event: FormEvent) {
    event.preventDefault()
    if (!blockForm || !professionalId) return
    if (blockForm.start_time >= blockForm.end_time) {
      setFormError('El término del bloqueo debe ser posterior al inicio.'); return
    }
    if (!blockReasons.some((option) => option.value === blockForm.reason)) {
      setFormError('Selecciona un motivo válido de la lista configurada en Django.'); return
    }
    const payload: BlockPayload = {
      branch: branchId, professional: professionalId, date: blockForm.date,
      start_time: blockForm.start_time, end_time: blockForm.end_time,
      reason: blockForm.reason.trim(), notes: blockForm.notes.trim(), is_active: true,
    }
    setSaving(true)
    try {
      if (blockForm.id) await api.updateBlock(blockForm.id, payload)
      else await api.createBlock(payload)
      setNotice({ text: blockForm.id ? 'Bloqueo actualizado.' : 'Bloqueo creado correctamente.', kind: 'success' })
      setBlockForm(null)
      await load(); setPreviewCount(null); onUpdated()
    } catch (error) { setFormError(textError(error)) }
    finally { setSaving(false) }
  }

  async function deactivateBlock(block: ProfessionalBlock) {
    if (!window.confirm('¿Quitar este bloqueo? La disponibilidad podrá aumentar inmediatamente.')) return
    setSaving(true)
    try {
      await api.deactivateBlock(block.id)
      setNotice({ text: 'Bloqueo desactivado.', kind: 'success' })
      await load(); setPreviewCount(null); onUpdated()
    } catch (error) { setNotice({ text: textError(error), kind: 'error' }) }
    finally { setSaving(false) }
  }

  async function preview() {
    setPreviewBusy(true)
    try {
      const result = await api.availability(branchId, professionalId, previewDate, previewDuration)
      setPreviewCount(result.total_slots)
    } catch (error) {
      setPreviewCount(null)
      setNotice({ text: textError(error), kind: 'error' })
    } finally { setPreviewBusy(false) }
  }

  return <div className="sched-page">
    <div className="sched-hero">
      <div><span className="sched-eyebrow"><CalendarClock size={14} /> CONFIGURACIÓN DE AGENDA</span>
        <h2>Horarios del equipo</h2><p>Organiza jornadas, pausas y excepciones sin salir del DIS.</p>
        <span className="sched-branch">{branchName}</span>
      </div>
      <div className="sched-hero-icon"><CalendarRange size={42} strokeWidth={1.5}/></div>
    </div>

    <div className="sched-toolbar surface">
      <label className="field sched-professional"><span>Profesional</span>
        <span className="sched-select-wrap"><select value={professionalId} onChange={(event) => changeProfessional(event.target.value)} disabled={saving || loading}>
          {professionals.map((item) => <option key={item.id} value={item.id}>{professionalLabel(item)}</option>)}
        </select><ChevronDown size={16}/></span>
      </label>
      <div className="sched-toolbar-actions">
        <button type="button" className="btn btn-secondary" disabled={loading || saving || !professionalId} onClick={() => void load()}><RefreshCcw size={16}/> Actualizar</button>
        <button type="button" className="btn btn-primary" disabled={!professionalId || saving} onClick={() => { setTab('weekly'); setFormError(''); setScheduleForm({ ...EMPTY_SCHEDULE }) }}><Plus size={16}/> Nueva jornada</button>
      </div>
    </div>

    {notice && <div className={`sched-notice sched-${notice.kind}`} role="alert">
      {notice.kind === 'success' ? <CheckCircle2 size={18}/> : <AlertCircle size={18}/>}
      <span>{notice.text}</span><button type="button" onClick={() => setNotice(null)} aria-label="Cerrar aviso">×</button>
    </div>}

    <div className="sched-metrics">
      <div className="sched-metric"><div className="sched-metric-icon mint"><Clock3 size={19}/></div><small>Horas en semana consultada</small><strong>{totalHours.toLocaleString('es-CL', {maximumFractionDigits:1})} h</strong><span>Vigencia aplicada a la semana seleccionada</span></div>
      <div className="sched-metric"><div className="sched-metric-icon blue"><CalendarDays size={19}/></div><small>Días de atención en la semana</small><strong>{weekdays} <em>/ 7</em></strong><span>Con jornadas registradas</span></div>
      <div className="sched-metric"><div className="sched-metric-icon amber"><Coffee size={19}/></div><small>Bloqueos activos</small><strong>{activeBlocks}</strong><span>Descansos y ausencias</span></div>
    </div>

    <section className="sched-content surface">
      <div className="sched-heading">
        <div><p className="eyebrow">GESTIÓN PROFESIONAL</p><h3>{selectedName}</h3><p>La planificación se aplica únicamente a la sucursal seleccionada.</p></div>
        <div className="sched-tabs" role="group" aria-label="Tipo de configuración">
          <button type="button" className={tab === 'weekly' ? 'active' : ''} onClick={() => setTab('weekly')}><CalendarDays size={15}/> Jornadas</button>
          <button type="button" className={tab === 'blocks' ? 'active' : ''} onClick={() => setTab('blocks')}><CalendarOff size={15}/> Excepciones</button>
        </div>
      </div>
      <div className="sched-options">
        <label><input type="checkbox" checked={showInactive} onChange={(e) => setShowInactive(e.target.checked)}/> Mostrar desactivados</label>
        <span><ShieldCheck size={15}/> Solo administradores pueden modificar horarios.</span>
      </div>
      {loading ? <div className="sched-loader"><LoaderCircle className="spin" size={22}/> Cargando jornadas...</div> : !professionalId ?
        <div className="sched-empty"><CalendarClock size={27}/><strong>No hay profesionales en esta sucursal</strong><p>Asigna profesionales a la sucursal antes de configurar sus horarios.</p></div> : tab === 'weekly' ?
        <div className="sched-week">
          {DAYS.map((day, weekday) => {
            const entries = visibleSchedules.filter((row) => row.weekday === weekday).sort((a,b) => a.start_time.localeCompare(b.start_time))
            const activeDay = entries.some((row) => row.is_active)
            return <article key={weekday} className={`sched-day ${activeDay?'sched-day-active':''}`}>
              <div className="sched-day-head"><span className="sched-day-number">{weekday + 1}</span><div><strong>{day}</strong><small>{activeDay ? 'Atención programada' : 'Sin jornada activa'}</small></div>
                <button type="button" title={`Agregar horario para ${day}`} disabled={saving} onClick={() => { setFormError(''); setScheduleForm({ ...EMPTY_SCHEDULE, weekday }) }}><Plus size={18}/></button>
              </div>
              {entries.length ? <div className="sched-shifts">{entries.map((item) => <div key={item.id} className={`sched-shift ${item.is_active ? '' : 'sched-shift-inactive'}`}>
                <div className="sched-shift-main"><Clock3 size={15}/><strong>{hhmm(item.start_time)} – {hhmm(item.end_time)}</strong><span>{duration(item.start_time,item.end_time).toLocaleString('es-CL',{maximumFractionDigits:1})} h</span></div>
                <div className="sched-shift-meta"><CalendarDays size={12}/> Desde {itemDate(item.valid_from)}{item.valid_until ? ` hasta ${itemDate(item.valid_until)}` : ' · Sin fecha de término'}</div>
                {!item.is_active && <div className="sched-muted-badge">Desactivado</div>}
                {item.is_active && <div className="sched-shift-actions"><button type="button" disabled={saving} onClick={() => { setFormError(''); setScheduleForm({ id:item.id, weekday:item.weekday, start_time:hhmm(item.start_time),end_time:hhmm(item.end_time),valid_from:item.valid_from,valid_until:item.valid_until||'' }) }}><Pencil size={13}/> Editar</button><button type="button" disabled={saving} onClick={() => void deactivateSchedule(item)}><Trash2 size={13}/> Desactivar</button></div>}
              </div>)}</div> : <p className="sched-day-empty">Sin horarios configurados</p>}
            </article>
          })}
        </div> : <div className="sched-blocks">
          <div className="sched-block-intro"><div><h4>Descansos y ausencias puntuales</h4><p>Bloquea intervalos específicos, como colación, vacaciones, capacitación o permisos. Las citas futuras deben reprogramarse antes.</p></div><button className="btn btn-primary" type="button" disabled={saving || reasonsLoading || !blockReasons.length} onClick={() => { setFormError(''); setBlockForm({ ...EMPTY_BLOCK, reason: blockReasons[0].value }) }}><Plus size={16}/> Crear bloqueo</button></div>
          {visibleBlocks.length ? <div className="sched-block-list">{visibleBlocks.map((item) => <div key={item.id} className={`sched-block-item ${!item.is_active ? 'sched-shift-inactive' : ''}`}>
            <div className="sched-block-icon"><CalendarOff size={18}/></div>
            <div className="sched-block-summary"><strong>{reasonLabel(item.reason) || 'Ausencia'} · {dateChile(item.start_at)}{item.branch === null ? ' · Toda la clínica' : ''}</strong><span>{timeChile(item.start_at)} – {timeChile(item.end_at)}{item.notes ? ` · ${item.notes}` : ''}</span>{!item.is_active && <small>Desactivado</small>}</div>
            {item.is_active && item.branch === branchId && <div className="sched-block-actions"><button type="button" className="btn btn-secondary btn-small" disabled={saving} onClick={() => { setFormError(''); setBlockForm({ id:item.id, date:itemDate(item.start_at), start_time:timeChile(item.start_at),end_time:timeChile(item.end_at),reason:item.reason,notes:item.notes }) }}><Pencil size={14}/> Editar</button><button type="button" className="btn btn-danger-subtle btn-small" disabled={saving} onClick={() => void deactivateBlock(item)}><Trash2 size={14}/> Quitar</button></div>}
          </div>)}</div> : <div className="sched-empty"><CalendarOff size={28}/><strong>Sin excepciones registradas</strong><p>Puedes añadir descansos o ausencias que bloqueen intervalos específicos.</p></div>}
        </div>}
    </section>

    <section className="sched-preview surface">
      <div className="sched-preview-heading"><Activity size={22}/><div><strong>Comprobar disponibilidad real</strong><p>Consulta cuántas horas quedan disponibles tras aplicar jornadas, ausencias y reservas.</p></div></div>
      <div className="sched-preview-controls"><label className="field"><span>Fecha</span><input type="date" value={previewDate} onChange={(e) => { setPreviewDate(e.target.value);setPreviewCount(null) }}/></label>
        <label className="field"><span>Duración</span><select value={previewDuration} onChange={(e) => { setPreviewDuration(Number(e.target.value));setPreviewCount(null) }}>{[15,30,45,60,90,120].map((v) => <option value={v} key={v}>{v} minutos</option>)}</select></label>
        <button className="btn btn-secondary" type="button" disabled={previewBusy || !professionalId} onClick={() => void preview()}>{previewBusy ? <LoaderCircle className="spin" size={16}/> : <CalendarClock size={16}/>} Consultar</button>
        {previewCount !== null && <div className="sched-preview-result"><strong>{previewCount}</strong><span>horarios disponibles</span></div>}
      </div>
      <div className="sched-bottom-hint"><Info size={15}/> Las pausas recurrentes pueden configurarse como dos jornadas por día, por ejemplo 09:00–13:00 y 14:00–18:00.</div>
    </section>

    {scheduleForm && <Modal title={scheduleForm.id ? 'Editar jornada' : 'Nueva jornada'} eyebrow="HORARIOS PROFESIONALES" onClose={() => { if (!saving) setScheduleForm(null) }}>
      <form className="form-stack sched-form" onSubmit={(e) => void submitSchedule(e)}>
        {formError && <div className="form-error" role="alert"><AlertCircle size={16}/>{formError}</div>}
        <div className="sched-form-context"><CalendarDays size={17}/> {selectedName} · {branchName}</div>
        <div className="form-grid">
          <label className="field"><span>Día de la semana *</span><select required value={scheduleForm.weekday} onChange={(e)=>setScheduleForm({...scheduleForm,weekday:Number(e.target.value)})}>{DAYS.map((day,index)=><option key={day} value={index}>{day}</option>)}</select></label>
          <label className="field"><span>Hora inicio *</span><input required type="time" step="300" value={scheduleForm.start_time} onChange={(e)=>setScheduleForm({...scheduleForm,start_time:e.target.value})}/></label>
          <label className="field"><span>Hora término *</span><input required type="time" step="300" value={scheduleForm.end_time} onChange={(e)=>setScheduleForm({...scheduleForm,end_time:e.target.value})}/></label>
          <label className="field"><span>Vigente desde *</span><input required type="date" value={scheduleForm.valid_from} onChange={(e)=>setScheduleForm({...scheduleForm,valid_from:e.target.value})}/></label>
          <label className="field"><span>Vigente hasta</span><input type="date" min={scheduleForm.valid_from} value={scheduleForm.valid_until} onChange={(e)=>setScheduleForm({...scheduleForm,valid_until:e.target.value})}/></label>
        </div>
        <p className="sched-form-note"><Info size={14}/> Para un horario excepcional de un solo día, utiliza la misma fecha en «desde» y «hasta», y selecciona su día de semana.</p>
        <div className="modal-actions"><button type="button" className="btn btn-secondary" disabled={saving} onClick={()=>setScheduleForm(null)}>Cancelar</button><button type="submit" className="btn btn-primary" disabled={saving}>{saving?<LoaderCircle className="spin" size={16}/>:<CheckCircle2 size={16}/>} Guardar jornada</button></div>
      </form>
    </Modal>}

    {blockForm && <Modal title={blockForm.id ? 'Editar bloqueo' : 'Nueva excepción'} eyebrow="DESCANSOS Y AUSENCIAS" onClose={() => { if (!saving) setBlockForm(null) }}>
      <form className="form-stack sched-form" onSubmit={(e) => void submitBlock(e)}>
        {formError && <div className="form-error" role="alert"><AlertCircle size={16}/>{formError}</div>}
        <div className="sched-form-context"><Coffee size={17}/> {selectedName} · {branchName}</div>
        <div className="form-grid">
          <label className="field"><span>Fecha *</span><input required type="date" value={blockForm.date} onChange={(e)=>setBlockForm({...blockForm,date:e.target.value})}/></label>
          <label className="field"><span>Desde *</span><input required type="time" step="300" value={blockForm.start_time} onChange={(e)=>setBlockForm({...blockForm,start_time:e.target.value})}/></label>
          <label className="field"><span>Hasta *</span><input required type="time" step="300" value={blockForm.end_time} onChange={(e)=>setBlockForm({...blockForm,end_time:e.target.value})}/></label>
          <label className="field"><span>Motivo *</span><select required value={blockForm.reason} onChange={(e)=>setBlockForm({...blockForm,reason:e.target.value})}>{!blockReasons.some((option) => option.value === blockForm.reason) && <option value={blockForm.reason} disabled>{blockForm.reason ? `Valor anterior: ${blockForm.reason}` : 'Selecciona un motivo'}</option>}{blockReasons.map((option)=><option key={option.value} value={option.value}>{option.label}</option>)}</select></label>
          <label className="field field-span2"><span>Nota administrativa (opcional)</span><textarea maxLength={250} rows={2} value={blockForm.notes} onChange={(e)=>setBlockForm({...blockForm,notes:e.target.value})} placeholder="No incluyas información clínica del paciente"/></label>
        </div>
        <p className="sched-form-note"><Info size={14}/> El sistema rechazará bloqueos que afecten reservas futuras existentes.</p>
        <div className="modal-actions"><button type="button" className="btn btn-secondary" disabled={saving} onClick={()=>setBlockForm(null)}>Cancelar</button><button type="submit" className="btn btn-primary" disabled={saving}>{saving?<LoaderCircle className="spin" size={16}/>:<CheckCircle2 size={16}/>} Guardar excepción</button></div>
      </form>
    </Modal>}
  </div>
}

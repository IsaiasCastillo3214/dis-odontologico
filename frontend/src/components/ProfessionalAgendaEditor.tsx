import {useCallback, useEffect, useState} from 'react'
import {CalendarDays, Clock3, LoaderCircle, Plus, Trash2} from 'lucide-react'
import * as api from '../lib/api'
import type {AdminBranch, ProfessionalSchedule} from '../types'

export type AgendaDraft = {
  branch: string; weekday: number; start_time: string; end_time: string;
  valid_from: string; valid_until: string
}
const DAYS = ['Lunes','Martes','Miércoles','Jueves','Viernes','Sábado','Domingo']
const today = () => new Intl.DateTimeFormat('en-CA', {timeZone:'America/Santiago',year:'numeric',month:'2-digit',day:'2-digit'}).format(new Date())
const blank = (branch: string): AgendaDraft => ({branch,weekday:0,start_time:'09:00',end_time:'13:00',valid_from:today(),valid_until:''})

export default function ProfessionalAgendaEditor({professionalId, branches, allowedBranches, draft, onDraftChange, disabled}: {
  professionalId?: string | null
  branches: AdminBranch[]
  allowedBranches: string[]
  draft: AgendaDraft[]
  onDraftChange: (items: AgendaDraft[]) => void
  disabled?: boolean
}) {
  const availableBranches = branches.filter(b => b.is_active && allowedBranches.includes(b.id))
  const [branch, setBranch] = useState(availableBranches[0]?.id || '')
  const [form, setForm] = useState<AgendaDraft>(blank(availableBranches[0]?.id || ''))
  const [rows, setRows] = useState<ProfessionalSchedule[]>([])
  const [editing, setEditing] = useState<string | null>(null)
  const [busy,setBusy] = useState(false)
  const [error,setError] = useState('')
  const [notice,setNotice] = useState('')

  useEffect(() => {
    if (availableBranches.some(b=>b.id === branch)) return
    setBranch(availableBranches[0]?.id || '')
  }, [branch, availableBranches.map(b=>b.id).join(',')])
  useEffect(()=>{setForm(f=>({...f,branch}));setEditing(null)},[branch])
  const load = useCallback(async()=>{
    if (!professionalId || !branch) {setRows([]);return}
    try {setRows(await api.schedules(branch,professionalId))}
    catch (e) {setError(e instanceof Error ? e.message : 'No se pudo cargar la jornada.')}
  },[professionalId,branch])
  useEffect(()=>{void load()},[load])

  function addDraft() {
    setError(''); setNotice('')
    if (!branch) {setError('Selecciona primero una sucursal.');return}
    if (form.start_time >= form.end_time) {setError('La hora de término debe ser posterior al inicio.');return}
    if (form.valid_until && form.valid_until < form.valid_from) {setError('La fecha de término no puede ser anterior.');return}
    onDraftChange([...draft,{...form,branch}])
  }
  async function saveExisting() {
    if (!professionalId || !branch || disabled) return
    if (form.start_time >= form.end_time) {setError('El horario de término debe ser posterior al inicio.');return}
    setBusy(true);setError('');setNotice('')
    try {
      const payload = {branch,professional:professionalId,weekday:form.weekday,
        start_time:form.start_time,end_time:form.end_time,valid_from:form.valid_from,
        valid_until:form.valid_until || null,is_active:true}
      if (editing) await api.updateSchedule(editing,payload)
      else await api.createSchedule(payload)
      await load();setEditing(null);setNotice('Jornada guardada.')
    } catch(e) {setError(e instanceof Error ? e.message : 'No se pudo guardar la jornada.')}
    finally {setBusy(false)}
  }
  async function removeExisting(item:ProfessionalSchedule) {
    if (!window.confirm('¿Desactivar esta jornada? No se puede si tiene citas futuras que dependan de ella.')) return
    setBusy(true);setError('')
    try {await api.deactivateSchedule(item.id);await load();setNotice('Jornada desactivada.')}
    catch(e) {setError(e instanceof Error ? e.message : 'No se pudo desactivar.')}
    finally {setBusy(false)}
  }

  return <section className="aga-profile">
    <div className="aga-profile-heading"><CalendarDays size={18}/><div><h4>Agenda del profesional</h4><p>Configura los días y turnos en que atiende. Sin jornadas activas no se mostrarán horas disponibles.</p></div></div>
    {!availableBranches.length ? <p className="aga-muted">Selecciona una sucursal autorizada para configurar su agenda.</p> : <>
      <label className="field"><span>Sucursal de la jornada</span><select value={branch} onChange={e=>setBranch(e.target.value)} disabled={busy || disabled}>
        {availableBranches.map(b=><option value={b.id} key={b.id}>{b.name}</option>)}
      </select></label>
      <div className="aga-schedule-form">
        <label className="field"><span>Día</span><select value={form.weekday} disabled={busy||disabled} onChange={e=>setForm(f=>({...f,weekday:Number(e.target.value)}))}>{DAYS.map((day,i)=><option key={day} value={i}>{day}</option>)}</select></label>
        <label className="field"><span>Desde</span><input type="time" step="300" disabled={busy||disabled} value={form.start_time} onChange={e=>setForm(f=>({...f,start_time:e.target.value}))}/></label>
        <label className="field"><span>Hasta</span><input type="time" step="300" disabled={busy||disabled} value={form.end_time} onChange={e=>setForm(f=>({...f,end_time:e.target.value}))}/></label>
        <label className="field"><span>Vigente desde</span><input type="date" disabled={busy||disabled} value={form.valid_from} onChange={e=>setForm(f=>({...f,valid_from:e.target.value}))}/></label>
        <label className="field"><span>Vigente hasta (opcional)</span><input type="date" disabled={busy||disabled} value={form.valid_until} onChange={e=>setForm(f=>({...f,valid_until:e.target.value}))}/></label>
        <button className="btn btn-secondary" type="button" disabled={busy||disabled} onClick={()=>void (professionalId ? saveExisting() : addDraft())}>
          {busy?<LoaderCircle size={15} className="spin"/>:<Plus size={15}/>} {professionalId ? editing ? 'Actualizar jornada' : 'Guardar jornada' : 'Agregar jornada'}
        </button>
      </div>
      {error&&<div className="form-error">{error}</div>}
      {notice&&<p className="aga-success">{notice}</p>}
      <div className="aga-schedule-list">
        {professionalId ? rows.filter(r=>r.is_active).map(r=><div className="aga-schedule-row" key={r.id}>
          <span><Clock3 size={15}/> <strong>{DAYS[r.weekday]}</strong> {r.start_time.slice(0,5)}–{r.end_time.slice(0,5)} <small>desde {r.valid_from}</small></span>
          <div><button type="button" disabled={busy||disabled} onClick={()=>{setEditing(r.id);setForm({branch,weekday:r.weekday,start_time:r.start_time.slice(0,5),end_time:r.end_time.slice(0,5),valid_from:r.valid_from,valid_until:r.valid_until||''})}}>Editar</button>
          <button type="button" disabled={busy||disabled} onClick={()=>void removeExisting(r)} aria-label="Desactivar jornada"><Trash2 size={14}/></button></div>
        </div>) : draft.filter(r=>r.branch===branch).map((r,i)=><div className="aga-schedule-row" key={`${r.weekday}-${r.start_time}-${i}`}>
          <span><Clock3 size={15}/> <strong>{DAYS[r.weekday]}</strong> {r.start_time}–{r.end_time} <small>desde {r.valid_from}</small></span>
          <button type="button" disabled={busy||disabled} onClick={()=>onDraftChange(draft.filter(x=>x!==r))}><Trash2 size={14}/></button>
        </div>)}
      </div>
      {!professionalId&&<p className="aga-muted">Las jornadas agregadas se guardarán después de crear el perfil profesional. Puedes agregar turnos para distintas sucursales.</p>}
      {professionalId&&<p className="aga-muted">Los cambios de jornada se guardan inmediatamente; no es necesario guardar otra vez el perfil.</p>}
    </>}
  </section>
}

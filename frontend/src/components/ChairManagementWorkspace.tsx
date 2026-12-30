import {useCallback,useEffect,useState,type FormEvent} from 'react'
import {Armchair,CalendarDays,LoaderCircle,Plus,RefreshCcw,Trash2} from 'lucide-react'
import * as api from '../lib/api'
import type {AdminBranch,AdminProfessional} from '../types'

const DAYS=['Lunes','Martes','Miércoles','Jueves','Viernes','Sábado','Domingo']
const today=()=>new Intl.DateTimeFormat('en-CA',{timeZone:'America/Santiago',year:'numeric',month:'2-digit',day:'2-digit'}).format(new Date())
const message=(e:unknown)=>e instanceof Error?e.message:'No fue posible guardar el cambio.'

export default function ChairManagementWorkspace({organizationId,branches}: {organizationId:string;branches:AdminBranch[]}) {
  const [branch,setBranch]=useState(branches.find(b=>b.is_active)?.id||'')
  const [settings,setSettings]=useState<{use_chairs:boolean;can_edit:boolean}|null>(null)
  const [chairs,setChairs]=useState<api.AgendaChair[]>([])
  const [assignments,setAssignments]=useState<api.AgendaAssignment[]>([])
  const [pros,setPros]=useState<AdminProfessional[]>([])
  const [newName,setNewName]=useState('')
  const [form,setForm]=useState({chair:'',professional:'',weekday:0,start_time:'09:00',end_time:'13:00',valid_from:today(),valid_until:''})
  const [busy,setBusy]=useState(false)
  const [error,setError]=useState('')
  const [notice,setNotice]=useState('')
  const load=useCallback(async()=>{
    if (!branch) return
    try {
      const [cfg,cs,as,ps]=await Promise.all([api.agendaSettings(branch),api.agendaChairs(branch),api.agendaAssignments(branch),api.catalogProfessionals(organizationId)])
      setSettings(cfg);setChairs(cs);setAssignments(as);setPros(ps)
      setForm(f=>({...f,chair:cs.find(c=>c.is_active)?.id||'',professional:ps.find(p=>p.professional_id&&p.is_active&&(p.all_branches_access||p.branches.includes(branch)))?.professional_id||''}))
    } catch(e) {setError(message(e))}
  },[branch,organizationId])
  useEffect(()=>{void load()},[load])
  const eligible=pros.filter(p=>p.professional_id&&p.is_active&&(p.all_branches_access||p.branches.includes(branch)))
  const name=(id:string)=>chairs.find(x=>x.id===id)?.name||'Sillón'
  const proName=(id:string)=>pros.find(x=>x.professional_id===id)?.full_name||'Profesional'
  async function run(job:()=>Promise<unknown>, success:string) {
    setBusy(true);setError('');setNotice('')
    try {await job();await load();setNotice(success)}
    catch(e) {setError(message(e))}
    finally {setBusy(false)}
  }
  async function addChair(e:FormEvent){e.preventDefault();if(!newName.trim())return;await run(()=>api.agendaCreateChair(branch,newName.trim()),'Sillón creado.');setNewName('')}
  async function addAssignment(e:FormEvent){e.preventDefault();await run(()=>api.agendaCreateAssignment({branch,chair:form.chair,professional:form.professional,
    weekday:form.weekday,start_time:form.start_time,end_time:form.end_time,
    valid_from:form.valid_from,valid_until:form.valid_until||null}), 'Asignación creada.')}

  return <div className="aga-chair-manager">
    <div className="aga-profile-heading"><Armchair size={22}/><div><h4>Sillones odontológicos por sucursal</h4><p>Activa esta modalidad solo donde la clínica organice atenciones por silla o box. La reserva exigirá profesional y sillón disponibles.</p></div></div>
    <div className="aga-manager-toolbar"><label className="field"><span>Sucursal</span><select value={branch} onChange={e=>setBranch(e.target.value)}>{branches.filter(b=>b.is_active).map(b=><option value={b.id} key={b.id}>{b.name}</option>)}</select></label>
      <button type="button" className="btn btn-secondary" disabled={busy} onClick={()=>void load()}><RefreshCcw size={15}/> Actualizar</button></div>
    {error&&<div className="form-error" role="alert">{error}</div>}
    {notice&&<p className="aga-success">{notice}</p>}
    {settings&&<div className="aga-settings"><label className="adm-switch"><input type="checkbox" disabled={busy||!settings.can_edit} checked={settings.use_chairs}
      onChange={e=>void run(()=>api.agendaUpdateSettings(branch,e.target.checked),'Configuración actualizada.')}/> Exigir sillón dental al reservar en esta sucursal</label>
      <p className="aga-muted">Si está desactivado, la agenda funciona como siempre. No es posible cambiar la modalidad si hay citas futuras vigentes sin migrar.</p></div>}
    <div className="aga-manager-cols"><section><h4>Sillones de esta sucursal</h4>
      <form className="aga-inline-form" onSubmit={e=>void addChair(e)}><input placeholder="Ej. Silla 1" required maxLength={60} value={newName} onChange={e=>setNewName(e.target.value)}/>
        <button type="submit" className="btn btn-primary" disabled={busy||!branch}><Plus size={16}/> Agregar</button></form>
      {chairs.map(c=><div className="aga-schedule-row" key={c.id}><span><Armchair size={16}/> {c.name} {!c.is_active&&<small>Inactivo</small>}</span>
        {c.is_active&&<button type="button" disabled={busy} onClick={()=>void run(()=>api.agendaUpdateChair(c.id,{is_active:false}), 'Sillón desactivado.')}>Desactivar</button>}</div>)}
      {!chairs.length&&<p className="aga-muted">Todavía no hay sillones configurados.</p>}
    </section>
    <section><h4>Asignación de sillones</h4><p className="aga-muted">Asigna días y horarios. Una misma silla puede usarse por distintos odontólogos en turnos no superpuestos.</p>
      <form className="aga-assignment-form" onSubmit={e=>void addAssignment(e)}>
        <label className="field"><span>Sillón</span><select required value={form.chair} onChange={e=>setForm(f=>({...f,chair:e.target.value}))}>{chairs.filter(c=>c.is_active).map(c=><option key={c.id} value={c.id}>{c.name}</option>)}</select></label>
        <label className="field"><span>Odontólogo</span><select required value={form.professional} onChange={e=>setForm(f=>({...f,professional:e.target.value}))}>{eligible.map(p=><option key={p.professional_id!} value={p.professional_id!}>{p.full_name}</option>)}</select></label>
        <label className="field"><span>Día</span><select value={form.weekday} onChange={e=>setForm(f=>({...f,weekday:Number(e.target.value)}))}>{DAYS.map((d,i)=><option key={d} value={i}>{d}</option>)}</select></label>
        <label className="field"><span>Desde</span><input required type="time" value={form.start_time} onChange={e=>setForm(f=>({...f,start_time:e.target.value}))}/></label>
        <label className="field"><span>Hasta</span><input required type="time" value={form.end_time} onChange={e=>setForm(f=>({...f,end_time:e.target.value}))}/></label>
        <label className="field"><span>Vigente desde</span><input required type="date" value={form.valid_from} onChange={e=>setForm(f=>({...f,valid_from:e.target.value}))}/></label>
        <label className="field"><span>Vigente hasta</span><input type="date" value={form.valid_until} onChange={e=>setForm(f=>({...f,valid_until:e.target.value}))}/></label>
        <button type="submit" className="btn btn-primary" disabled={busy||!form.chair||!form.professional}><CalendarDays size={16}/> Asignar turno</button>
      </form>
    </section></div>
    <section className="aga-assignments"><h4>Turnos asignados</h4>
      {assignments.filter(a=>a.is_active).map(a=><div className="aga-schedule-row" key={a.id}><span><Armchair size={16}/> <strong>{name(a.chair)}</strong> · {proName(a.professional)} · {DAYS[a.weekday]} {a.start_time}–{a.end_time}</span>
        <button type="button" disabled={busy} onClick={()=>void run(()=>api.agendaDeleteAssignment(a.id),'Turno desactivado.')}><Trash2 size={15}/> Quitar</button></div>)}
      {!assignments.some(a=>a.is_active)&&<p className="aga-muted">No hay asignaciones activas para esta sucursal.</p>}
    </section>
  </div>
}

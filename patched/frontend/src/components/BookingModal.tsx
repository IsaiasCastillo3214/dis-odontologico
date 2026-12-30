import {useCallback,useEffect,useRef,useState,type FormEvent} from 'react'
import {CalendarClock,Check,ChevronLeft,ChevronRight,Clock3,LoaderCircle,Info} from 'lucide-react'
import Modal from './Modal'
import * as api from '../lib/api'
import {chileToday,timeChile} from '../lib/format'
import type {Booking,Branch,Patient,Professional,Slot} from '../types'

type Props={
  branch:Branch;professionals:Professional[];patients:Patient[];booking?:Booking;
  initialDate?:string;initialProfessional?:string;initialSlot?:Slot;
  onClose:()=>void;onSaved:()=>Promise<void>|void
}
const weekdays=['LU','MA','MI','JU','VI','SÁ','DO']
function monthLabel(ym:string){return new Intl.DateTimeFormat('es-CL',{month:'long',year:'numeric',timeZone:'UTC'}).format(new Date(`${ym}-01T12:00:00Z`))}
function changeMonth(ym:string,n:number){const [y,m]=ym.split('-').map(Number);const dt=new Date(Date.UTC(y,m-1+n,1));return `${dt.getUTCFullYear()}-${String(dt.getUTCMonth()+1).padStart(2,'0')}`}
function elapsed(expires:string){return Math.max(0,Math.ceil((new Date(expires).getTime()-Date.now())/1000))}
function timeLeft(seconds:number){return `${Math.floor(seconds/60)}:${String(seconds%60).padStart(2,'0')}`}

export default function BookingModal({branch,professionals,patients,booking,initialDate,initialProfessional,onClose,onSaved}:Props){
  const [professional,setProfessional]=useState(booking?.professional||initialProfessional||professionals[0]?.id||'')
  const [patientId,setPatientId]=useState(booking?.patient||'')
  const [date,setDate]=useState(initialDate||booking?.start_at.slice(0,10)||chileToday())
  const [month,setMonth]=useState((initialDate||booking?.start_at.slice(0,10)||chileToday()).slice(0,7))
  const [duration,setDuration]=useState(booking?Math.round((new Date(booking.end_at).getTime()-new Date(booking.start_at).getTime())/60000):30)
  const [note,setNote]=useState(booking?.administrative_note||'')
  const [days,setDays]=useState<api.AgendaDay[]>([])
  const [availability,setAvailability]=useState<Awaited<ReturnType<typeof api.agendaDay>>|null>(null)
  const [selectedSlot,setSelectedSlot]=useState('')
  const [selectedChair,setSelectedChair]=useState('')
  const [chairOptions,setChairOptions]=useState<Array<{id:string;name:string}>>([])
  const [hold,setHold]=useState<api.AgendaHold|null>(null)
  const holdRef=useRef<string|null>(null)
  const [seconds,setSeconds]=useState(0)
  const [loading,setLoading]=useState(false)
  const [saving,setSaving]=useState(false)
  const [error,setError]=useState('')
  const active=useRef(true)

  const release=useCallback(async()=>{
    const token=holdRef.current
    holdRef.current=null
    setHold(null);setSelectedSlot('');setSelectedChair('');setChairOptions([]);setSeconds(0)
    if(token) try{await api.agendaReleaseHold(token)}catch{/* expira solo en servidor */}
  },[])
  // Vencimiento en backend: el contador de React es solo indicador visual.
  useEffect(()=>{
    active.current=true
    return()=>{
      active.current=false
      if(holdRef.current){void api.agendaReleaseHold(holdRef.current).catch(()=>{})}
    }
  },[])
  useEffect(()=>{
    if(!hold)return
    const tick=()=>{
      const left=elapsed(hold.expires_at);setSeconds(left)
      if(left===0){holdRef.current=null;setHold(null);setSelectedSlot('');setSelectedChair('');setError('El bloqueo de cinco minutos venció. Vuelve a seleccionar una hora.')}
    }
    tick();const id=window.setInterval(tick,1000);return()=>window.clearInterval(id)
  },[hold])

  const loadDay=useCallback(async()=>{
    if(!professional||!date)return
    setLoading(true)
    try{const result=await api.agendaDay(branch.id,professional,date,duration,booking?.id);if(active.current)setAvailability(result)}
    catch(e){if(active.current)setError(e instanceof Error?e.message:'No se pudo consultar la agenda.')}
    finally{if(active.current)setLoading(false)}
  },[branch.id,professional,date,duration,booking?.id])
  useEffect(()=>{
    void loadDay()
    const poll=window.setInterval(()=>{void loadDay()},20000)
    return()=>window.clearInterval(poll)
  },[loadDay])
  useEffect(()=>{
    let cancelled=false
    if(!professional)return
    api.agendaMonth(branch.id,professional,month,duration,booking?.id).then(r=>{if(!cancelled)setDays(r.days)})
      .catch(e=>{if(!cancelled)setError(e instanceof Error?e.message:'No se pudo consultar el calendario.')})
    return()=>{cancelled=true}
  },[branch.id,professional,month,duration,booking?.id])

  async function selectSlot(slot:api.AgendaSlot,chairId?:string){
    if(slot.status!=='available')return
    setSaving(true);setError('')
    try{
      await release()
      const chair=chairId||slot.chairs[0]?.id||''
      if(availability?.chairs_enabled&&!chair)throw new Error('No hay sillones disponibles para esta hora.')
      const result=await api.agendaCreateHold({branch:branch.id,professional,start_at:slot.start_at,end_at:slot.end_at,...(chair?{chair}:{}),...(booking?{booking:booking.id}:{})})
      if(!active.current)return
      holdRef.current=result.token;setHold(result);setSeconds(elapsed(result.expires_at))
      setSelectedSlot(slot.start_at);setSelectedChair(chair);setChairOptions(slot.chairs)
      await loadDay()
    }catch(e){setError(e instanceof Error?e.message:'El horario ya fue tomado por otra persona.');await loadDay()}
    finally{if(active.current)setSaving(false)}
  }
  async function submit(e:FormEvent<HTMLFormElement>){
    e.preventDefault()
    if(!hold||!holdRef.current||seconds===0){setError('Selecciona y bloquea una hora antes de guardar.');return}
    setSaving(true);setError('')
    try{
      if(booking)await api.rescheduleBooking(booking.id,hold.start_at,hold.end_at,selectedChair||undefined,hold.token)
      else await api.createBooking({branch:branch.id,professional,patient:patientId,start_at:hold.start_at,end_at:hold.end_at,
        administrative_note:note,chair:selectedChair||undefined,hold_token:hold.token})
      holdRef.current=null;setHold(null)
      await onSaved()
    }catch(e){setError(e instanceof Error?e.message:'No se pudo confirmar la reserva.');await loadDay()}
    finally{if(active.current)setSaving(false)}
  }
  const offset=((new Date(`${month}-01T12:00:00Z`).getUTCDay()+6)%7)
  const daysInMonth=new Date(Date.UTC(Number(month.slice(0,4)),Number(month.slice(5,7)),0)).getUTCDate()
  const dayMap=new Map(days.map(x=>[x.date,x]))
  return <Modal title={booking?'Reprogramar cita':'Nueva reserva'} eyebrow="AGENDA ODONTOLÓGICA" wide onClose={()=>{void release();onClose()}}>
    <form className="form-stack" onSubmit={e=>void submit(e)}>
      {error&&<div className="form-error" role="alert">{error}</div>}
      {booking&&<div className="form-context"><strong>{booking.patient_name}</strong><span>Hora actual: {timeChile(booking.start_at)}–{timeChile(booking.end_at)}</span></div>}
      <div className="form-grid">
        <label className="field"><span>Profesional *</span><select disabled={!!booking||saving} required value={professional} onChange={e=>{void release();setProfessional(e.target.value)}}>{professionals.map(p=><option key={p.id} value={p.id}>{api.professionalName(p)}</option>)}</select></label>
        {!booking&&<label className="field"><span>Paciente *</span><select disabled={saving} required value={patientId} onChange={e=>setPatientId(e.target.value)}><option value="">Selecciona un paciente</option>{patients.filter(p=>p.is_active).map(p=><option key={p.id} value={p.id}>{p.full_name}</option>)}</select></label>}
        <label className="field"><span>Duración</span><select disabled={saving} value={duration} onChange={e=>{void release();setDuration(Number(e.target.value))}}>{[15,30,45,60,90,120].map(v=><option value={v} key={v}>{v} minutos</option>)}</select></label>
      </div>
      <div className="aga-calendar">
        <div className="aga-calendar-head"><button type="button" className="btn btn-secondary btn-small" disabled={saving} onClick={()=>setMonth(m=>changeMonth(m,-1))}><ChevronLeft size={16}/></button>
          <strong style={{textTransform:'capitalize'}}>{monthLabel(month)}</strong>
          <button type="button" className="btn btn-secondary btn-small" disabled={saving} onClick={()=>setMonth(m=>changeMonth(m,1))}><ChevronRight size={16}/></button></div>
        <div className="aga-calendar-weekdays">{weekdays.map(x=><span key={x}>{x}</span>)}</div>
        <div className="aga-calendar-days">
          {Array.from({length:offset},(_,i)=><span className="aga-calendar-day aga-padding" key={`p${i}`}/>)}
          {Array.from({length:daysInMonth},(_,i)=>{
            const d=`${month}-${String(i+1).padStart(2,'0')}`;const item=dayMap.get(d)
            const st=item?.status||'off';return <button key={d} type="button" disabled={saving||st==='off'} title={item?`${item.free_slots} cupos libres`:'Sin jornada'}
              className={`aga-calendar-day aga-${st} ${date===d?'aga-picked':''}`}
              onClick={()=>{void release();setDate(d)}}>{i+1}</button>
          })}
        </div>
        <div className="aga-legend"><span>Disponible</span><span>Ocupado o bloqueado</span><span>Sin jornada</span></div>
      </div>
      <label className="field"><span>Fecha seleccionada</span><input type="date" min={chileToday()} disabled={saving} value={date} onChange={e=>{void release();setDate(e.target.value);setMonth(e.target.value.slice(0,7))}}/></label>
      <div className="slots-header"><strong>Horarios del {date}</strong><span>{loading?'Consultando…':`${availability?.total_slots||0} libres`}</span></div>
      {loading?<div className="loading-inline"><LoaderCircle size={16} className="spin"/> Consultando disponibilidad…</div>:
      !availability?.has_schedule?<div className="empty-inline"><CalendarClock size={17}/> El profesional no tiene jornada configurada para este día.</div>:
      <div className="aga-slot-grid" aria-label="Horarios de atención">
        {availability?.slots.map(s=>{
          const selected=s.start_at===selectedSlot&&!!hold
          return <button key={s.start_at} type="button" disabled={saving||(!selected&&s.status!=='available')}
            title={s.status==='available'?'Tomar hora durante 5 minutos':s.status==='held'?'Horario retenido temporalmente':'Ocupado o bloqueado'}
            className={`aga-slot ${s.status!=='available'?'aga-'+s.status:''} ${selected?'aga-slot-selected':''}`}
            onClick={()=>void selectSlot(s)}>{selected&&<Check size={12}/>} {s.start_time}</button>
        })}
      </div>}
      {hold&&<div className="aga-hold-indicator"><Clock3 size={15}/> Hora retenida durante {timeLeft(seconds)}. Confirma antes de que venza.</div>}
      {availability?.chairs_enabled&&chairOptions.length>1&&hold&&<label className="field"><span>Sillón asignado</span><select disabled={saving} value={selectedChair} onChange={e=>void selectSlot({start_at:hold.start_at,end_at:hold.end_at,start_time:'',end_time:'',status:'available',chairs:chairOptions},e.target.value)}>{chairOptions.map(c=><option value={c.id} key={c.id}>{c.name}</option>)}</select></label>}
      {availability?.chairs_enabled&&hold&&<p className="aga-muted">Sillón seleccionado: {chairOptions.find(x=>x.id===selectedChair)?.name||'Asignado a la reserva'}.</p>}
      {!booking&&<label className="field"><span>Nota administrativa (opcional)</span><textarea rows={2} maxLength={250} value={note} onChange={e=>setNote(e.target.value)} placeholder="Sin diagnósticos ni información clínica"/></label>}
      <p className="privacy-note"><Info size={14}/> El bloqueo vence automáticamente a los cinco minutos y protege la hora frente a otras recepcionistas.</p>
      <div className="modal-actions"><button type="button" className="btn btn-secondary" onClick={()=>{void release();onClose()}}>Cancelar</button>
        <button className="btn btn-primary" type="submit" disabled={saving||!hold||seconds===0||(!booking&&!patientId)}>
          {saving?<LoaderCircle size={16} className="spin"/>:<CalendarClock size={16}/>} {booking?'Confirmar nuevo horario':'Guardar reserva'}
        </button>
      </div>
    </form>
  </Modal>
}

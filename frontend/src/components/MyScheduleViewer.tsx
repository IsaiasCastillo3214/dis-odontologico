import {useEffect,useState} from 'react'
import {CalendarDays,Clock3,LoaderCircle,ShieldCheck} from 'lucide-react'
import * as api from '../lib/api'
import type {ProfessionalSchedule} from '../types'
const DAYS=['Lunes','Martes','Miércoles','Jueves','Viernes','Sábado','Domingo']
export default function MyScheduleViewer({branchId,branchName}: {branchId:string;branchName:string}) {
  const [rows,setRows]=useState<Array<Pick<ProfessionalSchedule,'id'|'weekday'|'start_time'|'end_time'|'valid_from'|'valid_until'|'is_active'>>>([])
  const [loading,setLoading]=useState(true)
  const [error,setError]=useState('')
  useEffect(()=>{let active=true;setLoading(true);setError('')
    api.agendaMySchedules(branchId).then(x=>{if(active)setRows(x)}).catch(e=>{if(active)setError(e instanceof Error?e.message:'No se pudo consultar la jornada.')})
      .finally(()=>{if(active)setLoading(false)})
    return()=>{active=false}
  },[branchId])
  return <section className="surface aga-own-schedule">
    <div className="aga-profile-heading"><CalendarDays size={24}/><div><h2>Mi agenda profesional</h2><p>{branchName} · Jornadas configuradas por administración</p></div></div>
    {loading?<p><LoaderCircle size={17} className="spin"/> Cargando jornada…</p>:error?<div className="form-error">{error}</div>:<>
      {DAYS.map((day,i)=>{const list=rows.filter(x=>x.is_active&&x.weekday===i);return <div className="aga-schedule-row" key={day}><span><Clock3 size={16}/> <strong>{day}</strong></span><span>{list.length ? list.map(x=>`${x.start_time.slice(0,5)}–${x.end_time.slice(0,5)}`).join(' · '):'Sin atención'}</span></div>})}
      <p className="aga-muted"><ShieldCheck size={16}/> Solo administración puede modificar tus jornadas. Los bloqueos y reservas se aplican sobre estos horarios.</p>
    </>}
  </section>
}

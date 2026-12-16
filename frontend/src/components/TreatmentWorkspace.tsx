import { useCallback, useEffect, useMemo, useState, type FormEvent } from 'react'
import {
  Activity, AlertCircle, ArrowRight, BookOpen, CalendarDays, Check, CheckCircle2,
  ChevronDown, ChevronRight, CircleDashed, ClipboardList, History,
  Info, Link2, LoaderCircle, Plus, RotateCcw, ShieldCheck, Stethoscope, Target,
  Trash2, X,
} from 'lucide-react'
import * as api from '../lib/api'
import type {
  ClinicalAppointment, DiagnosisEntry, DiagnosisStatus, OdontogramSnapshot,
  PlanStatus, ProcedureEntry, ProcedurePriority, ProcedureStatus, TreatmentOverview,
  TreatmentPlanEntry,
} from '../types'

type Action = {
  kind: 'DIAGNOSIS' | 'PLAN' | 'ITEM'
  target: string
  plan?: string
  status: DiagnosisStatus | PlanStatus | ProcedureStatus
  title: string
}
const diagnosisState: Record<DiagnosisStatus, string> = {
  ACTIVE: 'Activo', RESOLVED: 'Resuelto', ENTERED_IN_ERROR: 'Rectificado',
}
const planState: Record<PlanStatus, string> = {
  DRAFT: 'Borrador', ACTIVE: 'En ejecución', COMPLETED: 'Finalizado', CANCELLED: 'Cancelado',
}
const itemState: Record<ProcedureStatus, string> = {
  PENDING: 'Pendiente', IN_PROGRESS: 'En ejecución', COMPLETED: 'Realizado', CANCELLED: 'Cancelado',
}
const priorities: { value: ProcedurePriority; label: string }[] = [
  { value: 'ROUTINE', label: 'Normal' }, { value: 'IMPORTANT', label: 'Prioritario' },
  { value: 'URGENT', label: 'Urgente' },
]
const emptyItem = { description: '', tooth_code: '', diagnosis: '', priority: 'ROUTINE' as ProcedurePriority, estimated_sessions: 1 }

function stamp(date: string): string {
  const time = new Date(date)
  if (Number.isNaN(time.getTime())) return date
  return new Intl.DateTimeFormat('es-CL', {
    day: '2-digit', month: 'short', year: 'numeric', hour: '2-digit', minute: '2-digit',
    timeZone: 'America/Santiago',
  }).format(time)
}

function StatusTag({ value, label }: { value: string; label?: string }) {
  const text = label || ({ ...diagnosisState, ...planState, ...itemState } as Record<string, string>)[value] || value
  return <span className={`tx-tag tx-tag-${value.toLowerCase()}`}>{text}</span>
}

const textError = (error: unknown) => error instanceof Error ? error.message : 'No fue posible completar la operación.'

export default function TreatmentWorkspace({ branchId, patientId, patientName }: {
  branchId: string; patientId: string; patientName: string
}) {
  const [overview, setOverview] = useState<TreatmentOverview | null>(null)
  const [chart, setChart] = useState<OdontogramSnapshot | null>(null)
  const [appointments, setAppointments] = useState<ClinicalAppointment[]>([])
  const [loading, setLoading] = useState(true)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')
  const [showDiagnosis, setShowDiagnosis] = useState(false)
  const [showPlan, setShowPlan] = useState(false)
  const [diagnosisLabel, setDiagnosisLabel] = useState('')
  const [diagnosisTooth, setDiagnosisTooth] = useState('')
  const [diagnosisFinding, setDiagnosisFinding] = useState('')
  const [diagnosisNote, setDiagnosisNote] = useState('')
  const [planTitle, setPlanTitle] = useState('')
  const [planObjective, setPlanObjective] = useState('')
  const [expanded, setExpanded] = useState('')
  const [addingToPlan, setAddingToPlan] = useState('')
  const [itemDraft, setItemDraft] = useState({ ...emptyItem })
  const [showClosed, setShowClosed] = useState(false)
  const [historyPlan, setHistoryPlan] = useState('')
  const [action, setAction] = useState<Action | null>(null)
  const [actionReason, setActionReason] = useState('')
  const [actionAppointment, setActionAppointment] = useState('')

  const load = useCallback(async () => {
    setLoading(true)
    setError('')
    try {
      const [result, teeth, eligible] = await Promise.all([
        api.treatmentOverview(branchId, patientId),
        api.odontogram(branchId, patientId),
        api.clinicalAppointments(branchId, patientId),
      ])
      setOverview(result); setChart(teeth); setAppointments(eligible)
    } catch (e) { setError(textError(e)) }
    finally { setLoading(false) }
  }, [branchId, patientId])
  useEffect(() => { void load() }, [load])

  const activeDiagnoses = useMemo(() => overview?.diagnoses.filter((d) => d.status === 'ACTIVE') || [], [overview])
  const visibleDiagnoses = useMemo(() => overview?.diagnoses.filter((d) => showClosed || d.status === 'ACTIVE') || [], [overview, showClosed])
  const chartTeeth = chart?.teeth || []
  const chartFindings = useMemo(() => chartTeeth.flatMap(t => t.findings.map(f => ({
    id: f.id, tooth_code: t.code, finding: f.finding, surface: f.surface,
  }))), [chartTeeth])
  const activePlans = overview?.plans.filter((p) => p.status === 'ACTIVE') || []
  const proceduresPending = overview?.plans.flatMap((p) => p.items).filter(x => x.status === 'PENDING' || x.status === 'IN_PROGRESS').length || 0

  async function commit(task: () => Promise<TreatmentOverview>, success: string) {
    setBusy(true); setError(''); setNotice('')
    try {
      const next = await task()
      setOverview(next)
      setNotice(success)
      setAction(null); setActionReason(''); setActionAppointment('')
    } catch (e) {
      const message = textError(e)
      setError(e instanceof api.ApiError && e.status === 409 ? `${message} Usa «Actualizar» y vuelve a intentarlo.` : message)
    } finally { setBusy(false) }
  }

  async function submitDiagnosis(e: FormEvent) {
    e.preventDefault()
    if (busy) return
    setBusy(true); setError(''); setNotice('')
    try {
      const next = await api.createDiagnosis(branchId, patientId, {
        label: diagnosisLabel, tooth_code: diagnosisTooth,
        odontogram_event_id: diagnosisFinding || undefined, note: diagnosisNote,
      })
      setOverview(next); setShowDiagnosis(false)
      setDiagnosisLabel(''); setDiagnosisTooth(''); setDiagnosisFinding(''); setDiagnosisNote('')
      setNotice('Diagnóstico registrado con autor y fecha.')
    } catch (e) { setError(textError(e)) }
    finally { setBusy(false) }
  }

  async function submitPlan(e: FormEvent) {
    e.preventDefault()
    if (busy) return
    setBusy(true); setError(''); setNotice('')
    try {
      const next = await api.createTreatmentPlan(branchId, patientId, planTitle, planObjective)
      setOverview(next)
      setExpanded(next.plans[0]?.id || '')
      setShowPlan(false); setPlanTitle(''); setPlanObjective('')
      setNotice('Plan creado como borrador. Agrega procedimientos antes de activarlo.')
    } catch (e) { setError(textError(e)) }
    finally { setBusy(false) }
  }

  async function submitItem(e: FormEvent, plan: TreatmentPlanEntry) {
    e.preventDefault()
    if (busy) return
    setBusy(true); setError(''); setNotice('')
    try {
      const next = await api.addTreatmentProcedure(branchId, patientId, plan.id, {
        ...itemDraft, diagnosis: itemDraft.diagnosis || undefined,
        expected_version: plan.version,
      })
      setOverview(next)
      setItemDraft({ ...emptyItem }); setAddingToPlan('')
      setNotice('Procedimiento agregado y registrado en el historial del plan.')
    } catch (e) { setError(textError(e)) }
    finally { setBusy(false) }
  }

  function openAction(next: Action) {
    setAction(next); setActionReason(''); setActionAppointment('')
    setNotice(''); setError('')
  }

  async function executeAction() {
    if (!action || !overview || busy) return
    if (action.kind === 'DIAGNOSIS') {
      await commit(() => api.updateDiagnosisStatus(branchId, patientId, action.target,
        action.status as DiagnosisStatus, actionReason), 'Diagnóstico actualizado. Se conservó la anotación original.')
    } else {
      const plan = overview.plans.find((p) => p.id === (action.kind === 'PLAN' ? action.target : action.plan))
      if (!plan) return
      if (action.kind === 'PLAN') {
        await commit(() => api.updateTreatmentPlan(branchId, patientId, plan.id,
          action.status as PlanStatus, plan.version, actionReason), 'Estado del plan actualizado y auditado.')
      } else {
        await commit(() => api.updateTreatmentProcedure(branchId, patientId, plan.id, action.target,
          action.status as ProcedureStatus, plan.version, actionReason, actionAppointment),
        'Procedimiento actualizado con trazabilidad clínica.')
      }
    }
  }

  const needReason = !!action && (action.kind === 'DIAGNOSIS' || action.status === 'CANCELLED' || action.status === 'COMPLETED' && action.kind === 'ITEM')
  const needAppointment = action?.kind === 'ITEM' && action.status === 'COMPLETED'
  const canExecute = !busy && (!needReason || actionReason.trim().length >= 8) && (!needAppointment || !!actionAppointment)

  return <div className="tx-page">
    <section className="tx-hero">
      <div className="tx-hero-symbol"><Stethoscope size={26}/></div>
      <div className="tx-hero-copy"><span className="tx-kicker">MÓDULO CLÍNICO · 1.0</span>
        <h3>Diagnósticos y tratamientos</h3><p>Del hallazgo a la atención, con seguimiento y trazabilidad para {patientName}.</p></div>
      <button className="btn btn-secondary tx-refresh" type="button" onClick={() => void load()} disabled={busy || loading}>
        <RotateCcw size={15}/> Actualizar</button>
    </section>

    {error && <div className="tx-message tx-error" role="alert"><AlertCircle size={17}/>{error}</div>}
    {notice && <div className="tx-message tx-good" role="status"><CheckCircle2 size={17}/>{notice}</div>}

    {loading || !overview ? <div className="tx-loading"><LoaderCircle className="spin" size={22}/>{loading ? 'Cargando registros clínicos…' : 'No fue posible cargar la información.'}</div> : <>
      <div className="tx-metrics">
        <div className="tx-metric"><span><Activity size={17}/></span><strong>{activeDiagnoses.length}</strong><small>Diagnósticos activos</small></div>
        <div className="tx-metric"><span><ClipboardList size={17}/></span><strong>{activePlans.length}</strong><small>Planes en ejecución</small></div>
        <div className="tx-metric"><span><CircleDashed size={17}/></span><strong>{proceduresPending}</strong><small>Procedimientos pendientes</small></div>
        <div className="tx-metric"><span><CheckCircle2 size={17}/></span><strong>{overview.plans.reduce((s,p) => s + p.items.filter(i => i.status === 'COMPLETED').length,0)}</strong><small>Procedimientos realizados</small></div>
      </div>

      <section className="tx-section">
        <div className="tx-section-top"><div><div className="tx-overline">01 / EVALUACIÓN</div><h3><Target size={20}/> Diagnósticos</h3>
          <p>Registros clínicos asociados, cuando corresponde, a una pieza o hallazgo del odontograma.</p></div>
          <button type="button" className="btn btn-primary" onClick={() => setShowDiagnosis(!showDiagnosis)}><Plus size={15}/> Nuevo diagnóstico</button></div>
        {showDiagnosis && <form className="tx-form tx-form-tinted" onSubmit={(e) => void submitDiagnosis(e)}>
          <div className="tx-form-head"><strong>Registrar diagnóstico</strong><button type="button" aria-label="Cerrar" onClick={() => setShowDiagnosis(false)}><X size={17}/></button></div>
          <label className="tx-field tx-wide">Descripción clínica <input required minLength={3} maxLength={200} value={diagnosisLabel} onChange={e=>setDiagnosisLabel(e.target.value)} placeholder="Ej. Diagnóstico clínico evaluado por el odontólogo"/></label>
          <div className="tx-form-grid">
            <label className="tx-field">Pieza (opcional) <select value={diagnosisTooth} onChange={e=>{setDiagnosisTooth(e.target.value);setDiagnosisFinding('')}}><option value="">Sin pieza específica</option>
              {chartTeeth.map(t=><option key={t.code} value={t.code}>{t.code}{t.reference_tooth ? ` · extra junto a ${t.reference_tooth}` : ''}</option>)}</select></label>
            <label className="tx-field">Hallazgo del odontograma (opcional) <select value={diagnosisFinding} onChange={e=>{const v=e.target.value;setDiagnosisFinding(v);const finding=chartFindings.find(f=>f.id===v);if(finding)setDiagnosisTooth(finding.tooth_code)}}>
              <option value="">Sin hallazgo vinculado</option>{chartFindings.filter(f=>!diagnosisTooth||f.tooth_code===diagnosisTooth).map(f=><option key={f.id} value={f.id}>{f.tooth_code} · {f.finding} · {f.surface}</option>)}
            </select></label>
            <label className="tx-field tx-span2">Observación (opcional)<textarea rows={2} maxLength={3000} value={diagnosisNote} onChange={e=>setDiagnosisNote(e.target.value)} placeholder="Fundamentos y observaciones clínicas…"/></label>
          </div><div className="tx-form-foot"><span><ShieldCheck size={15}/> Se registra autor y fecha. No es posible borrar el diagnóstico.</span>
            <button className="btn btn-primary" disabled={busy || diagnosisLabel.trim().length < 3} type="submit"><Check size={16}/> Guardar diagnóstico</button></div>
        </form>}
        <div className="tx-filter-row"><span>{overview.diagnoses.length} diagnósticos registrados</span><label><input type="checkbox" checked={showClosed} onChange={e=>setShowClosed(e.target.checked)}/> Mostrar resueltos y rectificados</label></div>
        {!visibleDiagnoses.length ? <div className="tx-empty"><BookOpen size={23}/><strong>Sin diagnósticos visibles</strong><span>Agrega un diagnóstico tras la evaluación clínica.</span></div> :
          <div className="tx-diagnoses">{visibleDiagnoses.map(d=><article key={d.id} className="tx-diagnosis">
            <span className="tx-diagnosis-mark"><Stethoscope size={17}/></span>
            <div className="tx-diagnosis-body"><div className="tx-diagnosis-title"><strong>{d.label}</strong><StatusTag value={d.status} label={diagnosisState[d.status]}/></div>
              <div className="tx-meta">{d.tooth_code && <span><Target size={12}/> Pieza {d.tooth_code}</span>}{d.odontogram_event_id && <span><Link2 size={12}/> Vinculado al odontograma</span>}
                <span>{d.author} · {stamp(d.created_at)}</span></div>
              {d.note && <p>{d.note}</p>}
              {d.status !== 'ACTIVE' && d.events.length > 1 && <div className="tx-audit-detail"><History size={13}/> {d.events[d.events.length-1].action}: {d.events[d.events.length-1].reason}</div>}
            </div>
            {d.status==='ACTIVE' && <div className="tx-side-actions"><button type="button" onClick={()=>openAction({kind:'DIAGNOSIS',target:d.id,status:'RESOLVED',title:'Resolver diagnóstico'})}>Resolver</button>
              <button type="button" className="tx-subtle-danger" onClick={()=>openAction({kind:'DIAGNOSIS',target:d.id,status:'ENTERED_IN_ERROR',title:'Rectificar diagnóstico registrado por error'})}>Rectificar</button></div>}
          </article>)}</div>}
      </section>

      <section className="tx-section">
        <div className="tx-section-top"><div><div className="tx-overline">02 / PLANIFICACIÓN Y EJECUCIÓN</div><h3><ClipboardList size={20}/> Planes de tratamiento</h3>
          <p>Organiza procedimientos por prioridad, supervisa su ejecución y vincula cada realización con una atención.</p></div>
          <button type="button" className="btn btn-primary" onClick={()=>setShowPlan(!showPlan)}><Plus size={15}/> Crear plan</button></div>
        {showPlan && <form className="tx-form tx-form-tinted" onSubmit={e=>void submitPlan(e)}>
          <div className="tx-form-head"><strong>Nuevo plan de tratamiento</strong><button type="button" onClick={()=>setShowPlan(false)} aria-label="Cerrar"><X size={17}/></button></div>
          <label className="tx-field">Nombre del plan <input required minLength={5} maxLength={200} placeholder="Ej. Rehabilitación odontológica" value={planTitle} onChange={e=>setPlanTitle(e.target.value)}/></label>
          <label className="tx-field">Objetivo clínico <textarea required minLength={8} maxLength={4000} rows={3} placeholder="Objetivo de tratamiento definido tras la evaluación…" value={planObjective} onChange={e=>setPlanObjective(e.target.value)}/></label>
          <div className="tx-form-foot"><span><Info size={15}/> Comienza en borrador, sin ejecutar tratamientos.</span><button type="submit" className="btn btn-primary" disabled={busy || planTitle.trim().length < 5 || planObjective.trim().length < 8}><Check size={16}/> Crear borrador</button></div>
        </form>}
        {!overview.plans.length ? <div className="tx-empty"><ClipboardList size={24}/><strong>Aún no hay planes</strong><span>Crea un plan y agrega los procedimientos indicados por el profesional.</span></div> :
          <div className="tx-plans">{overview.plans.map(plan => {
            const isOpen = expanded === plan.id
            const total = plan.items.length
            const completed = plan.items.filter(i=>i.status==='COMPLETED').length
            const ratio = total ? Math.round(completed/total*100) : 0
            return <article key={plan.id} className={`tx-plan ${isOpen ? 'tx-plan-expanded':''}`}>
              <button type="button" className="tx-plan-summary" onClick={()=>setExpanded(isOpen?'':plan.id)} aria-expanded={isOpen}>
                <span className="tx-plan-icon"><ClipboardList size={19}/></span>
                <span className="tx-plan-title"><strong>{plan.title}</strong><small>Creado por {plan.author} · {stamp(plan.created_at)}</small></span>
                <StatusTag value={plan.status}/><span className="tx-plan-count">{completed}/{total} realizados</span>{isOpen?<ChevronDown size={18}/>:<ChevronRight size={18}/>}
              </button>
              <div className="tx-plan-progress"><div style={{width:`${ratio}%`}}/></div>
              {isOpen && <div className="tx-plan-content">
                <div className="tx-plan-objective"><Target size={16}/><div><strong>Objetivo clínico</strong><p>{plan.objective}</p></div></div>
                <div className="tx-plan-tools"><strong>Procedimientos ({total})</strong>
                  {(plan.status==='ACTIVE'||plan.status==='DRAFT') && <button type="button" onClick={()=>{setAddingToPlan(addingToPlan===plan.id?'':plan.id);setItemDraft({...emptyItem})}}><Plus size={14}/> Agregar procedimiento</button>}</div>
                {addingToPlan === plan.id && <form className="tx-form tx-add-item" onSubmit={e=>void submitItem(e,plan)}>
                  <label className="tx-field tx-span2">Procedimiento indicado <input required minLength={5} maxLength={240} value={itemDraft.description} onChange={e=>setItemDraft({...itemDraft,description:e.target.value})} placeholder="Ej. Restauración de superficie dentaria"/></label>
                  <div className="tx-form-grid">
                    <label className="tx-field">Diagnóstico relacionado <select value={itemDraft.diagnosis} onChange={e=>{const id=e.target.value;const d=activeDiagnoses.find(x=>x.id===id);setItemDraft({...itemDraft,diagnosis:id,tooth_code:d?.tooth_code||itemDraft.tooth_code})}}>
                      <option value="">Sin diagnóstico vinculado</option>{activeDiagnoses.map(d=><option key={d.id} value={d.id}>{d.tooth_code?`${d.tooth_code} · `:''}{d.label}</option>)}</select></label>
                    <label className="tx-field">Pieza (opcional) <select value={itemDraft.tooth_code} onChange={e=>setItemDraft({...itemDraft,tooth_code:e.target.value})}>
                      <option value="">No corresponde</option>{chartTeeth.map(t=><option key={t.code} value={t.code}>{t.code}</option>)}</select></label>
                    <label className="tx-field">Prioridad <select value={itemDraft.priority} onChange={e=>setItemDraft({...itemDraft,priority:e.target.value as ProcedurePriority})}>
                      {priorities.map(p=><option key={p.value} value={p.value}>{p.label}</option>)}</select></label>
                    <label className="tx-field">Sesiones estimadas <input type="number" min={1} max={60} value={itemDraft.estimated_sessions} onChange={e=>setItemDraft({...itemDraft,estimated_sessions:Number(e.target.value)})}/></label>
                  </div><div className="tx-form-foot"><span>Estimación clínica; no registra procedimientos realizados.</span><button disabled={busy||itemDraft.description.trim().length<5} type="submit" className="btn btn-primary"><Plus size={15}/> Agregar</button></div>
                </form>}
                {!plan.items.length ? <div className="tx-empty tx-empty-small"><CircleDashed size={19}/> Agrega procedimientos para activar el plan.</div> :
                  <div className="tx-item-list">{plan.items.map((item:ProcedureEntry, i:number)=><div className="tx-item" key={item.id}>
                    <div className="tx-item-num">{String(i+1).padStart(2,'0')}</div>
                    <div className="tx-item-body"><div className="tx-item-main"><strong>{item.description}</strong><StatusTag value={item.status}/></div>
                      <div className="tx-meta">{item.tooth_code && <span>Pieza {item.tooth_code}</span>}<span>{item.estimated_sessions} sesion(es) estimada(s)</span>
                        {item.diagnosis && <span><Link2 size={11}/> Con diagnóstico</span>}<span className={`tx-priority tx-priority-${item.priority.toLowerCase()}`}>{priorities.find(x=>x.value===item.priority)?.label}</span></div></div>
                    {plan.status === 'ACTIVE' && <div className="tx-side-actions">
                      {item.status==='PENDING' && <button type="button" onClick={()=>openAction({kind:'ITEM',target:item.id,plan:plan.id,status:'IN_PROGRESS',title:'Iniciar procedimiento'})}><ArrowRight size={13}/> Iniciar</button>}
                      {item.status==='IN_PROGRESS' && <button type="button" onClick={()=>openAction({kind:'ITEM',target:item.id,plan:plan.id,status:'COMPLETED',title:'Registrar procedimiento realizado'})}><Check size={13}/> Realizado</button>}
                      {['PENDING','IN_PROGRESS'].includes(item.status) && <button className="tx-subtle-danger" type="button" onClick={()=>openAction({kind:'ITEM',target:item.id,plan:plan.id,status:'CANCELLED',title:'Cancelar procedimiento'})}><Trash2 size={13}/> Cancelar</button>}
                    </div>}
                  </div>)}</div>}
                <div className="tx-plan-footer"><div><button type="button" className="tx-history-toggle" onClick={()=>setHistoryPlan(historyPlan===plan.id?'':plan.id)}><History size={15}/> Historial de acciones ({plan.events.length}) <ChevronDown size={13}/></button>
                  <small>Versión {plan.version} · {stamp(plan.updated_at)}</small></div>
                  <div className="tx-plan-state-actions">
                    {plan.status==='DRAFT' && <button className="btn btn-primary" type="button" disabled={!plan.items.length} onClick={()=>openAction({kind:'PLAN',target:plan.id,status:'ACTIVE',title:'Activar plan de tratamiento'})}><ArrowRight size={15}/> Activar plan</button>}
                    {plan.status==='ACTIVE' && <button className="btn btn-primary" type="button" disabled={!plan.items.length || !plan.items.some(i=>i.status==='COMPLETED') || plan.items.some(i=>!['COMPLETED','CANCELLED'].includes(i.status))} onClick={()=>openAction({kind:'PLAN',target:plan.id,status:'COMPLETED',title:'Finalizar plan de tratamiento'})}><Check size={15}/> Finalizar plan</button>}
                    {['DRAFT','ACTIVE'].includes(plan.status) && <button className="btn btn-secondary" type="button" onClick={()=>openAction({kind:'PLAN',target:plan.id,status:'CANCELLED',title:'Cancelar plan de tratamiento'})}>Cancelar plan</button>}
                  </div></div>
                {historyPlan === plan.id && <div className="tx-timeline">{plan.events.slice().reverse().map(ev=><div className="tx-timeline-event" key={ev.id}><span className="tx-timeline-dot"/><div><strong>{ev.action.replaceAll('_',' ').toLowerCase()}</strong><small>{ev.author} · {stamp(ev.created_at)}</small><p>{ev.reason}</p>{ev.appointment&&<small><CalendarDays size={12}/> Atención: {ev.appointment.slice(0,8)}…</small>}</div></div>)}</div>}
              </div>}
            </article>
          })}</div>}
      </section>
      <div className="tx-security"><ShieldCheck size={17}/><span>Solo profesionales autorizados. Los diagnósticos y procedimientos conservan su historial. Este módulo no calcula presupuestos ni propone decisiones clínicas automáticamente.</span></div>
    </>}

    {action && <div className="tx-dialog-shade" role="presentation" onMouseDown={(e)=>{if(e.target===e.currentTarget&&!busy)setAction(null)}}>
      <section className="tx-dialog" role="dialog" aria-modal="true" aria-labelledby="tx-dialog-title">
        <div className="tx-dialog-head"><div><span className="tx-kicker">CONFIRMACIÓN CLÍNICA</span><h3 id="tx-dialog-title">{action.title}</h3></div><button type="button" aria-label="Cerrar" disabled={busy} onClick={()=>setAction(null)}><X size={19}/></button></div>
        <p>Esta acción quedará registrada con fecha, hora y profesional responsable. No reemplaza ni elimina los registros anteriores.</p>
        {needAppointment && <label className="tx-field">Atención vinculada (obligatoria) <select value={actionAppointment} onChange={e=>setActionAppointment(e.target.value)}>
          <option value="">Selecciona una atención clínica</option>{appointments.map(a=><option key={a.id} value={a.id}>{stamp(a.start_at)} · {a.status==='COMPLETED'?'Finalizada':'En atención'}</option>)}
        </select>{!appointments.length && <small>No hay atenciones iniciadas o finalizadas asignadas a este odontólogo.</small>}</label>}
        <label className="tx-field">Motivo y antecedentes {needReason?'(obligatorio)':'(opcional)'}<textarea rows={4} maxLength={3000} placeholder={needAppointment?'Describe brevemente la ejecución clínica realizada…':'Justificación de esta transición…'} value={actionReason} onChange={e=>setActionReason(e.target.value)}/></label>
        <div className="tx-dialog-actions"><button className="btn btn-secondary" disabled={busy} onClick={()=>setAction(null)} type="button">Volver</button>
          <button className="btn btn-primary" disabled={!canExecute} onClick={()=>void executeAction()} type="button">{busy?<LoaderCircle className="spin" size={16}/>:<Check size={16}/>} Confirmar</button></div>
      </section></div>}
  </div>
}

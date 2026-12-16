import { useEffect, useMemo, useState, type FormEvent } from 'react'
import {
  AlertCircle, ArrowRight, CalendarClock, Check, CheckCircle2, ChevronDown,
  ClipboardList, History, Info, LoaderCircle, Plus, RefreshCcw, RotateCcw,
  Scan, ShieldCheck, Sparkles, Stethoscope, X,
} from 'lucide-react'
import * as api from '../lib/api'
import type {
  OdontogramAction, OdontogramChange, OdontogramEvent, OdontogramSnapshot, OdontogramTooth,
  ToothFinding, ToothState, ToothSurface,
} from '../types'

type Dentition = 'PERMANENT' | 'PRIMARY' | 'MIXED'
type EditorMode = 'state' | 'finding'
type Notice = { kind: 'ok' | 'error'; text: string }
type ChangeWithoutVersion<T> = T extends unknown ? Omit<T, 'expected_version'> : never
type ChangePayload = ChangeWithoutVersion<OdontogramChange>

const FDI_ARCHES = {
  PERMANENT: [
    { title: 'Superior', halves: [['18','17','16','15','14','13','12','11'], ['21','22','23','24','25','26','27','28']] },
    { title: 'Inferior', halves: [['48','47','46','45','44','43','42','41'], ['31','32','33','34','35','36','37','38']] },
  ],
  PRIMARY: [
    { title: 'Superior temporal', halves: [['55','54','53','52','51'], ['61','62','63','64','65']] },
    { title: 'Inferior temporal', halves: [['85','84','83','82','81'], ['71','72','73','74','75']] },
  ],
}
const ALL_FDI = [...FDI_ARCHES.PERMANENT.flatMap((a) => a.halves.flat()), ...FDI_ARCHES.PRIMARY.flatMap((a) => a.halves.flat())]
const STATE_OPTIONS: { value: Exclude<ToothState, 'UNASSESSED'>; label: string }[] = [
  { value: 'PRESENT', label: 'Presente' },
  { value: 'MISSING', label: 'Ausente (causa no determinada)' },
  { value: 'EXTRACTED', label: 'Extraída' },
  { value: 'AGENESIS', label: 'Agenesia' },
  { value: 'UNERUPTED', label: 'No erupcionada' },
  { value: 'IMPACTED', label: 'Incluida o retenida' },
  { value: 'IMPLANT', label: 'Implante' },
]
const STATE_LABELS: Record<ToothState,string> = {
  UNASSESSED: 'Sin evaluar', ...Object.fromEntries(STATE_OPTIONS.map(x => [x.value, x.label])),
} as Record<ToothState,string>
const FINDING_OPTIONS: { value: ToothFinding; label: string }[] = [
  { value: 'CARIES', label: 'Caries' }, { value: 'RESTORATION', label: 'Restauración' },
  { value: 'SEALANT', label: 'Sellante' }, { value: 'CROWN', label: 'Corona' },
  { value: 'ENDODONTIC', label: 'Endodoncia' }, { value: 'FRACTURE', label: 'Fractura' },
  { value: 'WEAR', label: 'Desgaste' }, { value: 'MOBILITY', label: 'Movilidad' },
  { value: 'OTHER', label: 'Otro hallazgo' },
]
const FINDING_LABELS = Object.fromEntries(FINDING_OPTIONS.map(v => [v.value,v.label])) as Record<ToothFinding,string>
const ACTION_LABELS: Record<OdontogramAction,string> = {
  SET_STATE: 'Cambio de estado', ADD_FINDING: 'Hallazgo', RESOLVE_FINDING: 'Hallazgo resuelto',
  ADD_SUPERNUMERARY: 'Pieza supernumeraria', VOID_EVENT: 'Rectificación',
}
const FINDING_COLORS: Record<ToothFinding,string> = {
  CARIES: '#e15c64', RESTORATION: '#4889d9', SEALANT: '#20a69a', CROWN: '#8c6dc3',
  ENDODONTIC: '#976dc5', FRACTURE: '#e1a34f', WEAR: '#d6a24e', MOBILITY: '#e8996f', OTHER: '#817fa0',
}
const TERMINAL = new Set<ToothState>(['EXTRACTED', 'MISSING', 'AGENESIS'])

function stamp(raw: string | null): string {
  if (!raw) return 'Sin modificaciones'
  const d = new Date(raw)
  if (Number.isNaN(d.getTime())) return raw
  return new Intl.DateTimeFormat('es-CL', { day:'2-digit',month:'short',year:'numeric',hour:'2-digit',minute:'2-digit',timeZone:'America/Santiago' }).format(d)
}
function toothName(code: string) {
  if (code.startsWith('SN-')) return 'Pieza adicional ' + code
  const digit = Number(code.slice(1))
  const names = ['','Incisivo central','Incisivo lateral','Canino','Primer premolar','Segundo premolar','Primer molar','Segundo molar','Tercer molar']
  return `${code} · ${names[digit]}`
}
function surfaceName(surface: ToothSurface) {
  return ({ WHOLE:'Pieza completa', M:'Mesial', D:'Distal', V:'Vestibular', L:'Lingual / palatina', O:'Oclusal', I:'Incisal' })[surface]
}
function surfaceOptions(tooth: OdontogramTooth): ToothSurface[] {
  const reference = tooth.reference_tooth || tooth.code
  return ['WHOLE', 'M', 'D', 'V', 'L', Number(reference[1]) <= 3 ? 'I' : 'O'] as ToothSurface[]
}
function colorFor(tooth: OdontogramTooth, surface: ToothSurface): string {
  const found = [...tooth.findings].reverse().find(x => x.surface === surface || x.surface === 'WHOLE')
  return found ? FINDING_COLORS[found.finding] : '#f6f9fd'
}
function ToothTile({ tooth, active, select }: { tooth: OdontogramTooth; active:boolean; select:()=>void }) {
  const reference = tooth.reference_tooth || tooth.code
  const mesialRight = '1458'.includes(reference[0])
  const segments = [
    { code:mesialRight?'D':'M' as ToothSurface, points:'7,6 21,18 21,36 7,50' },
    { code:mesialRight?'M':'D' as ToothSurface, points:'45,6 31,18 31,36 45,50' },
    { code:'V' as ToothSurface, points:'7,6 45,6 31,18 21,18' },
    { code:'L' as ToothSurface, points:'7,50 45,50 31,36 21,36' },
    { code:(Number(reference[1]) <= 3 ? 'I' : 'O') as ToothSurface, points:'21,18 31,18 31,36 21,36' },
  ]
  const inactive = TERMINAL.has(tooth.state)
  const tooltip = `${toothName(tooth.code)}. ${STATE_LABELS[tooth.state]}. ${tooth.findings.length} hallazgos activos.`
  return <button type="button" className={`odo-tooth ${active?'odo-tooth-selected':''} ${inactive?'odo-tooth-inactive':''}`} onClick={select} title={tooltip} aria-label={tooltip} aria-pressed={active}>
    <span className="odo-tooth-no">{tooth.code}</span>
    <svg viewBox="0 0 52 56" role="img" aria-hidden="true">
      <path d="M7 6 Q26 -1 45 6 L46 40 Q43 52 26 53 Q8 52 6 40 Z" fill="#f6f9fd" stroke={active?'#286ad1':'#c2cfdb'} strokeWidth="2.2" />
      {segments.map(s => <polygon key={s.code} points={s.points} fill={colorFor(tooth,s.code as ToothSurface)} stroke="#a5b6c9" strokeWidth="1" strokeLinejoin="round" />)}
      {inactive && <path d="M10 10 L43 47 M43 10 L10 47" stroke="#e46e73" strokeWidth="3.4" strokeLinecap="round"/>}
      {tooth.state === 'IMPLANT' && <circle cx="26" cy="27" r="10" fill="none" stroke="#8b69d3" strokeWidth="2.4" strokeDasharray="3 2"/>}
      {tooth.state === 'IMPACTED' && <path d="M26 10 L43 42 L9 42 Z" fill="none" stroke="#cc9440" strokeWidth="2.4"/>}
    </svg>
    <span className={`odo-tooth-dot ${tooth.state==='UNASSESSED'?'dot-neutral':inactive?'dot-missing':tooth.findings.length?'dot-finding':'dot-present'}`}/>
  </button>
}

export default function OdontogramWorkspace({branchId, patientId, patientName}: {branchId:string; patientId:string; patientName:string}) {
  const [data,setData] = useState<OdontogramSnapshot|null>(null)
  const [loading,setLoading] = useState(true)
  const [saving,setSaving] = useState(false)
  const [notice,setNotice] = useState<Notice|null>(null)
  const [dentition,setDentition] = useState<Dentition>('PERMANENT')
  const [selectedCode,setSelectedCode] = useState('')
  const [editor,setEditor] = useState<EditorMode>('state')
  const [stateValue,setStateValue] = useState<Exclude<ToothState,'UNASSESSED'>>('PRESENT')
  const [findingValue,setFindingValue] = useState<ToothFinding>('CARIES')
  const [surface,setSurface] = useState<ToothSurface>('WHOLE')
  const [note,setNote] = useState('')
  const [historyOpen,setHistoryOpen] = useState(false)
  const [onlySelected,setOnlySelected] = useState(true)
  const [addExtra,setAddExtra] = useState(false)
  const [reference,setReference] = useState('11')
  const [extraNote,setExtraNote] = useState('')
  const [resolveId,setResolveId] = useState('')
  const [resolveNote,setResolveNote] = useState('')
  const [voidId,setVoidId] = useState('')
  const [voidNote,setVoidNote] = useState('')

  useEffect(() => {
    let ignore=false
    setLoading(true); setData(null); setSelectedCode(''); setNotice(null)
    api.odontogram(branchId,patientId).then(v => {if(!ignore)setData(v)})
      .catch((err:unknown)=>{if(!ignore)setNotice({kind:'error',text:err instanceof Error?err.message:'No se pudo consultar el odontograma.'})})
      .finally(()=>{if(!ignore)setLoading(false)})
    return ()=>{ignore=true}
  },[branchId,patientId])

  const selected=useMemo(()=>data?.teeth.find(t=>t.code===selectedCode)||null,[data,selectedCode])
  const extras=useMemo(()=>data?.teeth.filter(t=>t.code.startsWith('SN-'))||[],[data])
  const visibleTeeth=useMemo(()=>data?.teeth.filter(t=>dentition==='MIXED'||t.dentition===dentition)||[],[data,dentition])
  const evaluated=visibleTeeth.filter(t=>t.state!=='UNASSESSED').length
  const findings=visibleTeeth.reduce((sum,t)=>sum+t.findings.length,0)
  const events=data?.events.filter(ev=>!onlySelected||!selectedCode||ev.tooth_code===selectedCode)||[]

  async function refresh() {
    try {setData(await api.odontogram(branchId,patientId));setNotice(null)}
    catch(err){setNotice({kind:'error',text:err instanceof Error?err.message:'No se pudo actualizar.'})}
  }
  async function applyChange(payload: ChangePayload, message:string) {
    if(!data||saving)return
    setSaving(true);setNotice(null)
    try {
      const next=await api.saveOdontogramChange(branchId,patientId,{...payload,expected_version:data.version} as Parameters<typeof api.saveOdontogramChange>[2])
      setData(next);setNote('');setResolveId('');setResolveNote('');setVoidId('');setVoidNote('');setExtraNote('');setAddExtra(false)
      if(payload.action==='ADD_SUPERNUMERARY') {
        const added=next.events[0]?.tooth_code
        if(added) {setSelectedCode(added);setDentition('MIXED')}
      }
      setNotice({kind:'ok',text:message})
    } catch(err) {
      const conflict=err instanceof api.ApiError && err.status===409
      setNotice({kind:'error',text:conflict?'La ficha cambió en otra sesión. Actualiza el odontograma antes de guardar.':err instanceof Error?err.message:'No se pudo guardar el cambio.'})
    } finally {setSaving(false)}
  }
  function select(code:string) {
    setSelectedCode(code); setNote('');setResolveId('');setVoidId('');setSurface('WHOLE')
    const tooth=data?.teeth.find(t=>t.code===code)
    setStateValue(tooth && tooth.state!=='UNASSESSED'?tooth.state:'PRESENT')
  }
  async function submit(event:FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if(!selected||!note.trim()||note.trim().length<5)return
    if(editor==='state') {
      if(['EXTRACTED','AGENESIS','IMPLANT'].includes(stateValue) && !window.confirm('Este estado tiene relevancia clínica. ¿Confirma su registro en la historia del paciente?'))return
      await applyChange({action:'SET_STATE',tooth_code:selected.code,state:stateValue,note:note.trim()},'Estado dental registrado con trazabilidad.')
    } else {
      await applyChange({action:'ADD_FINDING',tooth_code:selected.code,finding:findingValue,surface,note:note.trim()},'Hallazgo clínico registrado.')
    }
  }
  async function submitExtra(event:FormEvent<HTMLFormElement>){
    event.preventDefault()
    if(extraNote.trim().length<5)return
    if(!window.confirm('Se registrará una pieza adicional con identificador interno y referencia anatómica. ¿Continuar?'))return
    await applyChange({action:'ADD_SUPERNUMERARY',reference_tooth:reference,note:extraNote.trim()},'Pieza adicional registrada, sin alterar códigos FDI.')
  }
  async function resolveFinding() {
    if(!selected||resolveNote.trim().length<5||!resolveId)return
    await applyChange({action:'RESOLVE_FINDING',tooth_code:selected.code,target_event:resolveId,note:resolveNote.trim()},'Hallazgo resuelto; el registro original permanece en el historial.')
  }
  async function voidEvent() {
    if(voidNote.trim().length<5||!voidId)return
    if(!window.confirm('Esta rectificación se incorporará al historial y dejará sin efecto el registro seleccionado. No elimina evidencia. ¿Confirmar?'))return
    await applyChange({action:'VOID_EVENT',target_event:voidId,note:voidNote.trim()},'Rectificación registrada. La evidencia original se mantiene.')
  }

  if(loading)return <div className="odo-loading"><LoaderCircle size={23} className="spin"/> Cargando odontograma protegido…</div>
  if(!data)return <div className="odo-loading">{notice?.text||'No se pudo abrir el odontograma.'}<button className="btn btn-secondary" onClick={()=>void refresh()}>Reintentar</button></div>

  return <div className="odo-workspace">
    <div className="odo-hero">
      <div className="odo-hero-icon"><Scan size={22}/></div>
      <div className="odo-hero-copy"><div className="odo-kicker">ODONTOGRAMA CLÍNICO</div><h3>Mapa dental del paciente</h3><p>{patientName} · Registro clínico estructurado por pieza y superficie</p></div>
      <button className="btn btn-secondary btn-small" type="button" onClick={()=>void refresh()} disabled={saving}><RefreshCcw size={16}/> Actualizar</button>
    </div>
    {notice&&<div role="alert" className={`odo-alert ${notice.kind==='ok'?'odo-success':'odo-error'}`}><span>{notice.kind==='ok'?<CheckCircle2 size={17}/>:<AlertCircle size={17}/>}</span>{notice.text}<button aria-label="Cerrar aviso" type="button" onClick={()=>setNotice(null)}><X size={14}/></button></div>}
    <div className="odo-metrics">
      <div className="odo-metric"><span><Stethoscope size={17}/></span><div><strong>{evaluated}<small> / {visibleTeeth.length}</small></strong><p>Posiciones evaluadas</p></div></div>
      <div className="odo-metric"><span><ClipboardList size={17}/></span><div><strong>{findings}</strong><p>Hallazgos activos</p></div></div>
      <div className="odo-metric"><span><Sparkles size={17}/></span><div><strong>{extras.length}</strong><p>Piezas adicionales</p></div></div>
      <div className="odo-metric odo-metric-last"><span><CalendarClock size={17}/></span><div><strong className="odo-metric-date">{stamp(data.updated_at)}</strong><p>Última actualización</p></div></div>
    </div>
    <div className="odo-content-grid">
      <section className="odo-diagram">
        <header className="odo-panel-head"><div><h4>Odontograma</h4><p>Vista anatómica FDI · Selecciona una pieza para registrar información clínica.</p></div>
          <div className="odo-modes" role="group" aria-label="Tipo de dentición">
            {([['PERMANENT','Permanente'],['PRIMARY','Temporal'],['MIXED','Mixta']] as const).map(([v,label])=><button key={v} type="button" aria-pressed={dentition===v} className={dentition===v?'active':''} onClick={()=>{setDentition(v);setSelectedCode('')}}>{label}</button>)}
          </div>
        </header>
        <div className="odo-orientation"><span>Derecha del paciente</span><span>Izquierda del paciente</span></div>
        <div className="odo-arch-scroll">
          {(['PERMANENT','PRIMARY'] as const).filter(d=>dentition==='MIXED'||dentition===d).map(d=><div className="odo-dentition-group" key={d}>
            {dentition==='MIXED'&&<h5>{d==='PERMANENT'?'Dentición permanente':'Dentición temporal'}</h5>}
            {FDI_ARCHES[d].map((arch,index)=><div className="odo-arch" key={arch.title}>
              <div className="odo-arch-caption"><span className="odo-dentition-line"/>{arch.title}<span className="odo-dentition-line"/></div>
              <div className={`odo-arch-halves odo-${d.toLowerCase()}`}>
                {arch.halves.map((half,side)=><div key={side} className="odo-half" role="group" aria-label={`${arch.title} ${side===0?'derecha':'izquierda'} del paciente`}>
                  {half.map(code=>{const t=data.teeth.find(x=>x.code===code);return t?<ToothTile key={code} tooth={t} active={selectedCode===code} select={()=>select(code)}/>:null})}
                </div>)}
              </div>
              {index===0&&<div className="odo-arch-gap">{d==='PERMANENT'?'Arcada superior / inferior':'Dentición temporal'}</div>}
            </div>)}
          </div>)}
        </div>
        {!!extras.length&&<div className="odo-extras"><h5>Piezas supernumerarias</h5><div className="odo-extra-list">{extras.map(t=><button type="button" key={t.code} className={`odo-extra-chip ${selectedCode===t.code?'active':''}`} onClick={()=>select(t.code)}><Plus size={15}/>{t.code}<small>Junto a {t.reference_tooth}</small></button>)}</div></div>}
        <div className="odo-legend" aria-label="Leyenda del odontograma">
          <span><i className="odo-legend-dot"/> Sin evaluar</span><span><i className="odo-legend-dot present"/> Evaluada</span>
          <span><i className="odo-legend-dot missing"/> Ausencia</span><span><i className="odo-legend-dot caries"/> Caries</span><span><i className="odo-legend-dot restoration"/> Restauración</span><span><i className="odo-legend-dot implant"/> Implante</span>
        </div>
        <p className="odo-note"><Info size={15}/> Los dibujos representan posiciones anatómicas, no dientes confirmados ni piezas sanas. El profesional debe documentar cada hallazgo.</p>
      </section>
      <aside className="odo-editor">
        {!selected?<div className="odo-editor-empty"><div><Scan size={30}/></div><h4>Selecciona una pieza</h4><p>Haz clic sobre un diente para consultar sus antecedentes, registrar su estado o agregar hallazgos por superficie.</p><span><ShieldCheck size={15}/> Cada cambio queda en la historia clínica</span></div>:<>
          <div className="odo-editor-head"><div><span className="odo-kicker">PIEZA SELECCIONADA</span><h4>{selected.code} <span>{selected.dentition==='PRIMARY'?'Temporal':'Permanente'}</span></h4><p>{toothName(selected.code)}</p></div><button type="button" className="odo-close" onClick={()=>setSelectedCode('')} aria-label="Cerrar selección"><X size={17}/></button></div>
          <div className="odo-current-state"><span>Situación registrada</span><strong className={TERMINAL.has(selected.state)?'has-missing':''}>{STATE_LABELS[selected.state]}</strong></div>
          <div className="odo-editor-tabs"><button type="button" className={editor==='state'?'active':''} onClick={()=>setEditor('state')}>Estado</button><button type="button" className={editor==='finding'?'active':''} onClick={()=>setEditor('finding')}>Hallazgo</button></div>
          <form className="odo-edit-form" onSubmit={e=>{void submit(e)}}>
            {editor==='state'?<label><span>Estado clínico</span><select value={stateValue} onChange={e=>setStateValue(e.target.value as Exclude<ToothState,'UNASSESSED'>)}>{STATE_OPTIONS.map(o=><option value={o.value} key={o.value}>{o.label}</option>)}</select></label>:<>
              <label><span>Tipo de hallazgo</span><select value={findingValue} onChange={e=>setFindingValue(e.target.value as ToothFinding)}>{FINDING_OPTIONS.map(o=><option key={o.value} value={o.value}>{o.label}</option>)}</select></label>
              <label><span>Superficie dental</span><select value={surface} onChange={e=>setSurface(e.target.value as ToothSurface)}>{surfaceOptions(selected).map(s=><option key={s} value={s}>{surfaceName(s)}</option>)}</select></label>
              {selected.state==='UNASSESSED'&&<div className="odo-form-hint"><Info size={15}/> Antes de registrar un hallazgo, documenta la presencia de la pieza en «Estado».</div>}
            </>}
            <label><span>Justificación / observación clínica <b>*</b></span><textarea value={note} maxLength={1500} required minLength={5} rows={4} onChange={e=>setNote(e.target.value)} placeholder="Describe el motivo, evaluación o hallazgo observado…"/></label>
            <button type="submit" className="btn btn-primary odo-submit" disabled={saving||note.trim().length<5||editor==='finding'&&!['PRESENT','IMPLANT','IMPACTED'].includes(selected.state)}>{saving?<LoaderCircle className="spin" size={16}/>:<Check size={17}/>} Registrar {editor==='state'?'estado':'hallazgo'}</button>
          </form>
          <div className="odo-active-findings"><div className="odo-subhead">Hallazgos activos <span>{selected.findings.length}</span></div>
            {selected.findings.length===0?<p className="odo-empty-note">No hay hallazgos registrados como activos para esta pieza.</p>:selected.findings.map(f=><div className="odo-active-item" key={f.id}><div className="odo-active-title"><i style={{background:FINDING_COLORS[f.finding]}}/><strong>{FINDING_LABELS[f.finding]}</strong><small>{surfaceName(f.surface)}</small></div><p>{f.note}</p><div className="odo-active-foot"><small>{f.author} · {stamp(f.created_at)}</small><button type="button" onClick={()=>{setResolveId(resolveId===f.id?'':f.id);setResolveNote('')}}>Resolver</button></div>{resolveId===f.id&&<div className="odo-inline-form"><textarea value={resolveNote} onChange={e=>setResolveNote(e.target.value)} minLength={5} maxLength={1500} placeholder="Motivo de resolución (obligatorio)"/><div><button type="button" onClick={()=>setResolveId('')}>Cancelar</button><button type="button" disabled={saving||resolveNote.trim().length<5} onClick={()=>void resolveFinding()}>Confirmar resolución</button></div></div>}</div>)}
          </div>
        </>}
      </aside>
    </div>
    <div className="odo-footer-actions"><div><strong>Variantes anatómicas</strong><p>Registrar dientes adicionales conservando los códigos FDI habituales.</p></div><button className="btn btn-secondary" type="button" onClick={()=>setAddExtra(o=>!o)}><Plus size={17}/> Pieza supernumeraria <ChevronDown size={15}/></button></div>
    {addExtra&&<form className="odo-extra-form" onSubmit={e=>{void submitExtra(e)}}><label>Referencia anatómica FDI<select value={reference} onChange={e=>setReference(e.target.value)}>{ALL_FDI.map(code=><option key={code} value={code}>{toothName(code)}</option>)}</select></label><label>Justificación clínica<textarea required minLength={5} maxLength={1500} rows={2} value={extraNote} onChange={e=>setExtraNote(e.target.value)} placeholder="Motivo y posición observada de la pieza adicional"/></label><button className="btn btn-primary" type="submit" disabled={saving||extraNote.trim().length<5}><Plus size={17}/> Agregar al registro</button></form>}
    <section className="odo-history-section"><header className="odo-history-head"><div><History size={19}/><div><h4>Historial odontológico</h4><p>{data.events_total} movimientos registrados · Sin eliminación de eventos</p></div></div><button className="btn btn-secondary btn-small" type="button" onClick={()=>setHistoryOpen(open=>!open)}>{historyOpen?'Ocultar historial':'Ver historial'} <ArrowRight size={15}/></button></header>
      {historyOpen&&<div className="odo-history-body"><label className="odo-history-filter"><input type="checkbox" checked={onlySelected} onChange={e=>setOnlySelected(e.target.checked)}/> Mostrar solo pieza seleccionada</label>
        {events.length===0?<p className="odo-empty-note">No hay eventos registrados con este filtro.</p>:<div className="odo-timeline">{events.map((e:OdontogramEvent)=><article className={`odo-event ${e.voided?'voided':''}`} key={e.id}>
          <div className="odo-event-icon">{e.action==='VOID_EVENT'?<RotateCcw size={16}/>:e.action==='RESOLVE_FINDING'?<CheckCircle2 size={16}/>:<Stethoscope size={16}/>}</div>
          <div className="odo-event-content"><div className="odo-event-title"><strong>{ACTION_LABELS[e.action]}</strong><span>Pieza {e.tooth_code}</span>{e.voided&&<span className="odo-voided">Rectificado</span>}</div>
            <p>{e.note}</p><small>{e.author} · {stamp(e.created_at)}{e.state?' · '+(STATE_LABELS[e.state as ToothState]||e.state):''}{e.finding?' · '+(FINDING_LABELS[e.finding as ToothFinding]||e.finding):''}</small>
            {!e.voided&&!['VOID_EVENT','ADD_SUPERNUMERARY'].includes(e.action)&&<button type="button" className="odo-amend-link" onClick={()=>{setVoidId(voidId===e.id?'':e.id);setVoidNote('')}}><RotateCcw size={14}/> Rectificar este registro</button>}
            {voidId===e.id&&<div className="odo-inline-form"><p>La rectificación no elimina ni reescribe el evento original.</p><textarea minLength={5} maxLength={1500} value={voidNote} onChange={x=>setVoidNote(x.target.value)} placeholder="Fundamento de la rectificación"/><div><button type="button" onClick={()=>setVoidId('')}>Cancelar</button><button type="button" disabled={saving||voidNote.trim().length<5} onClick={()=>void voidEvent()}>Registrar rectificación</button></div></div>}
          </div>
        </article>)}</div>}
        {data.events_total>data.events.length&&<div className="odo-form-hint"><Info size={16}/> Se muestran los 150 movimientos más recientes; el servidor conserva todo el historial.</div>}
      </div>}
    </section>
    <div className="odo-security-foot"><ShieldCheck size={16}/><span>Información sanitaria restringida. Registro por profesional y sucursal, con historial permanente y protección contra cambios simultáneos.</span></div>
  </div>
}

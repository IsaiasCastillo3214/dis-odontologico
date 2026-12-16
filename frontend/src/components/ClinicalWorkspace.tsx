import { useEffect, useMemo, useState, type FormEvent } from 'react'
import {
  AlertCircle, BookOpenCheck, Check, ChevronRight, ClipboardPenLine, Clock,
  FileHeart, History, LoaderCircle, LockKeyhole, Search, ShieldCheck,
  Stethoscope, UserRound, RotateCcw, PencilLine, Scan, ListChecks, FileText,
} from 'lucide-react'
import * as api from '../lib/api'
import OdontogramWorkspace from './OdontogramWorkspace'
import TreatmentWorkspace from './TreatmentWorkspace'
import EstimateWorkspace from './EstimateWorkspace'
import type {
  ClinicalAppointment, ClinicalAudit, ClinicalEligiblePatient, ClinicalHistory,
  ClinicalHistoryField, ClinicalNote,
} from '../types'

const SECTIONS: { id: ClinicalHistoryField; title: string; hint: string }[] = [
  { id: 'allergies', title: 'Alergias y reacciones', hint: 'Fármacos, materiales y reacciones referidas.' },
  { id: 'medications', title: 'Medicamentos actuales', hint: 'Medicamentos y antecedentes informados por el paciente.' },
  { id: 'medical_conditions', title: 'Antecedentes médicos', hint: 'Enfermedades y condiciones médicas relevantes.' },
  { id: 'surgeries', title: 'Cirugías y hospitalizaciones', hint: 'Antecedentes quirúrgicos y hospitalarios.' },
  { id: 'dental_history', title: 'Antecedentes odontológicos', hint: 'Tratamientos previos e historia dental relevante.' },
  { id: 'clinical_alerts', title: 'Alertas clínicas', hint: 'Precauciones que el equipo clínico debe conocer.' },
]
const EMPTY = Object.fromEntries(SECTIONS.map(({ id }) => [id, ''])) as Record<ClinicalHistoryField, string>
type Tab = 'history' | 'notes' | 'audit' | 'odontogram' | 'treatment' | 'estimates'
type Flash = { text: string; kind: 'good' | 'bad' }

function stamp(date: string | null): string {
  if (!date) return 'Sin modificaciones'
  const parsed = new Date(date)
  return Number.isNaN(parsed.getTime()) ? date : new Intl.DateTimeFormat('es-CL', {
    day: '2-digit', month: 'short', year: 'numeric', hour: '2-digit', minute: '2-digit',
    timeZone: 'America/Santiago',
  }).format(parsed)
}

export default function ClinicalWorkspace({ branchId, branchName, initialPatientId }:
  { branchId: string; branchName: string; initialPatientId?: string }) {
  const [people, setPeople] = useState<ClinicalEligiblePatient[]>([])
  const [patientId, setPatientId] = useState('')
  const [filter, setFilter] = useState('')
  const [loadingList, setLoadingList] = useState(true)
  const [loadingRecord, setLoadingRecord] = useState(false)
  const [history, setHistory] = useState<ClinicalHistory | null>(null)
  const [draft, setDraft] = useState<Record<ClinicalHistoryField, string>>({ ...EMPTY })
  const [notes, setNotes] = useState<ClinicalNote[]>([])
  const [appointments, setAppointments] = useState<ClinicalAppointment[]>([])
  const [audit, setAudit] = useState<ClinicalAudit[]>([])
  const [noteText, setNoteText] = useState('')
  const [appointmentId, setAppointmentId] = useState('')
  const [tab, setTab] = useState<Tab>('history')
  const [flash, setFlash] = useState<Flash | null>(null)
  const [pending, setPending] = useState(false)
  const [amendId, setAmendId] = useState('')
  const [amendReason, setAmendReason] = useState('')
  const [amendText, setAmendText] = useState('')

  useEffect(() => {
    let cancelled = false
    setLoadingList(true)
    setFlash(null)
    api.clinicalPatients(branchId).then((items) => {
      if (cancelled) return
      setPeople(items)
      setPatientId((current) => items.some((p) => p.id === current) ? current :
        items.some((p) => p.id === initialPatientId) ? initialPatientId! : items[0]?.id || '')
    }).catch((error: unknown) => {
      if (!cancelled) setFlash({ kind: 'bad', text: error instanceof Error ? error.message : 'No fue posible consultar pacientes autorizados.' })
    }).finally(() => { if (!cancelled) setLoadingList(false) })
    return () => { cancelled = true }
  }, [branchId, initialPatientId])

  useEffect(() => {
    let cancelled = false
    setHistory(null); setDraft({ ...EMPTY }); setNotes([]); setAudit([]); setAppointments([])
    setNoteText(''); setAppointmentId(''); setAmendId(''); setFlash(null)
    if (!patientId) return
    setLoadingRecord(true)
    Promise.all([
      api.clinicalHistory(branchId, patientId),
      api.clinicalNotes(branchId, patientId),
      api.clinicalAudit(branchId, patientId),
      api.clinicalAppointments(branchId, patientId),
    ]).then(([record, loadedNotes, changes, eligible]) => {
      if (cancelled) return
      setHistory(record)
      setDraft(Object.fromEntries(SECTIONS.map(({ id }) => [id, record[id]])) as Record<ClinicalHistoryField, string>)
      setNotes(loadedNotes); setAudit(changes); setAppointments(eligible)
      setAppointmentId(eligible[0]?.id || '')
    }).catch((error: unknown) => {
      if (!cancelled) setFlash({ kind: 'bad', text: error instanceof Error ? error.message : 'No fue posible abrir la ficha clínica.' })
    }).finally(() => { if (!cancelled) setLoadingRecord(false) })
    return () => { cancelled = true }
  }, [branchId, patientId])

  const patient = people.find((p) => p.id === patientId)
  const dirty = useMemo(() => history !== null && SECTIONS.some(({ id }) => draft[id] !== history[id]), [draft, history])
  const found = people.filter((p) => `${p.full_name} ${p.document_number}`.toLocaleLowerCase('es-CL')
    .includes(filter.trim().toLocaleLowerCase('es-CL')))

  async function reloadHistory() {
    if (!patientId) return
    const current = await api.clinicalHistory(branchId, patientId)
    setHistory(current)
    setDraft(Object.fromEntries(SECTIONS.map(({ id }) => [id, current[id]])) as Record<ClinicalHistoryField, string>)
    setAudit(await api.clinicalAudit(branchId, patientId))
  }

  async function saveHistory(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (!history || !dirty || pending) return
    setPending(true); setFlash(null)
    try {
      const updates = Object.fromEntries(SECTIONS.filter(({ id }) => draft[id] !== history[id])
        .map(({ id }) => [id, draft[id]])) as Partial<Record<ClinicalHistoryField, string>>
      const updated = await api.saveClinicalHistory(branchId, patientId, updates, history.updated_at)
      setHistory(updated)
      setDraft(Object.fromEntries(SECTIONS.map(({ id }) => [id, updated[id]])) as Record<ClinicalHistoryField, string>)
      setAudit(await api.clinicalAudit(branchId, patientId))
      setFlash({ kind: 'good', text: 'Antecedentes guardados. El cambio quedó registrado en auditoría.' })
    } catch (error) {
      setFlash({ kind: 'bad', text: error instanceof Error ? error.message : 'No se guardaron los antecedentes.' })
    } finally { setPending(false) }
  }

  async function saveNote(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (!appointmentId || !noteText.trim() || pending) return
    setPending(true); setFlash(null)
    try {
      await api.createClinicalNote(branchId, patientId, appointmentId, noteText)
      setNotes(await api.clinicalNotes(branchId, patientId))
      setNoteText('')
      setFlash({ kind: 'good', text: 'Evolución registrada. El texto original ya no se puede editar.' })
    } catch (error) {
      setFlash({ kind: 'bad', text: error instanceof Error ? error.message : 'No se pudo registrar la evolución.' })
    } finally { setPending(false) }
  }

  async function saveAmendment(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (!amendId || pending) return
    if (!window.confirm('¿Registrar esta rectificación? Quedará anexada permanentemente a la evolución original.')) return
    setPending(true); setFlash(null)
    try {
      await api.amendClinicalNote(branchId, amendId, amendReason, amendText)
      setNotes(await api.clinicalNotes(branchId, patientId))
      setAmendId(''); setAmendReason(''); setAmendText('')
      setFlash({ kind: 'good', text: 'Rectificación registrada sin sobrescribir la evolución original.' })
    } catch (error) {
      setFlash({ kind: 'bad', text: error instanceof Error ? error.message : 'No se pudo registrar la rectificación.' })
    } finally { setPending(false) }
  }

  return <div className="clinical-page">
    <div className="page-heading clinical-heading">
      <div><p className="eyebrow">FICHA CLÍNICA 1.0</p><h2>Atención con contexto.</h2>
        <p>Antecedentes y evolución odontológica de pacientes con atención asignada en {branchName}.</p></div>
      <span className="clinical-private-tag"><LockKeyhole size={15} /> Información clínica restringida</span>
    </div>
    <div className="clinical-layout">
      <aside className="surface clinical-patient-pane">
        <div className="clinical-pane-head"><span><UserRound size={18} /> Pacientes autorizados</span><span>{people.length}</span></div>
        <label className="search-input clinical-search"><Search size={17} />
          <input type="search" placeholder="Buscar paciente…" aria-label="Buscar paciente autorizado" value={filter} onChange={(e) => setFilter(e.target.value)} /></label>
        <div className="clinical-patient-list">
          {loadingList ? <p className="clinical-muted">Cargando pacientes…</p> : !found.length ?
            <p className="clinical-muted">No hay pacientes con acceso clínico para este odontólogo en la sucursal. Necesita tener una cita asignada.</p> :
            found.map((p) => <button key={p.id} className={`clinical-patient-option ${patientId === p.id ? 'selected' : ''}`} type="button"
              onClick={() => { if (dirty && !window.confirm('Hay antecedentes sin guardar. ¿Cambiar de paciente?')) return; setPatientId(p.id) }}>
              <span className="clinical-person-initial">{p.full_name.charAt(0).toUpperCase()}</span>
              <span className="clinical-person-name"><strong>{p.full_name}</strong><small>{p.document_number || 'Sin documento informado'}</small></span>
              <ChevronRight size={16}/></button>)}
        </div>
        <div className="clinical-side-note"><ShieldCheck size={16} /><span>Los permisos se validan en Django por clínica, sucursal, profesional y cita asignada.</span></div>
      </aside>
      <section className="surface clinical-content">
        {flash && <div role="alert" className={`clinical-notice clinical-notice-${flash.kind}`}><AlertCircle size={16}/>{flash.text}</div>}
        {!patientId ? <div className="clinical-placeholder"><FileHeart size={36}/><h3>Sin paciente seleccionado</h3><p>Selecciona un paciente autorizado para abrir su ficha.</p></div> :
          loadingRecord || !history ? <div className="clinical-placeholder"><LoaderCircle size={24} className="spin"/><p>Cargando información clínica…</p></div> : <>
            <div className="clinical-profile"><div className="clinical-profile-icon"><FileHeart size={23}/></div>
              <div><p className="eyebrow">PACIENTE</p><h3>{patient?.full_name}</h3><small>{patient?.document_number || 'Sin documento'} · {branchName}</small></div></div>
            <div className="clinical-tabs" role="tablist" aria-label="Secciones de ficha clínica">
              <button role="tab" aria-selected={tab === 'history'} className={tab === 'history' ? 'active' : ''} type="button" onClick={() => setTab('history')}><BookOpenCheck size={17}/> Antecedentes</button>
              <button role="tab" aria-selected={tab === 'notes'} className={tab === 'notes' ? 'active' : ''} type="button" onClick={() => setTab('notes')}><ClipboardPenLine size={17}/> Evoluciones <span>{notes.length}</span></button>
              <button role="tab" aria-selected={tab === 'audit'} className={tab === 'audit' ? 'active' : ''} type="button" onClick={() => setTab('audit')}><History size={17}/> Auditoría</button>
              <button role="tab" aria-selected={tab === 'odontogram'} className={tab === 'odontogram' ? 'active' : ''} type="button" onClick={() => setTab('odontogram')}><Scan size={17}/> Odontograma</button>
              <button role="tab" aria-selected={tab === 'treatment'} className={tab === 'treatment' ? 'active' : ''} type="button" onClick={() => setTab('treatment')}><ListChecks size={17}/> Tratamientos</button>
              <button role="tab" aria-selected={tab === 'estimates'} className={tab === 'estimates' ? 'active' : ''} type="button" onClick={() => setTab('estimates')}><FileText size={17}/> Presupuestos</button>
            </div>
            {tab === 'treatment' && <TreatmentWorkspace key={`${branchId}:${patientId}`} branchId={branchId} patientId={patientId} patientName={patient?.full_name || ''} />}
            {tab === 'estimates' && <EstimateWorkspace key={`${branchId}:${patientId}`} branchId={branchId} branchName={branchName} patientId={patientId} patientName={patient?.full_name || ''} />}
            {tab === 'odontogram' && <OdontogramWorkspace key={`${branchId}:${patientId}`} branchId={branchId} patientId={patientId} patientName={patient?.full_name || ''} />}
            {tab === 'history' && <form onSubmit={(e) => { void saveHistory(e) }}>
              <div className="clinical-section-title"><div><h3>Antecedentes del paciente</h3><p>Información aportada durante la anamnesis. Documenta con claridad la fuente cuando corresponda.</p></div></div>
              <div className="clinical-form-grid">{SECTIONS.map(({ id, title, hint }) => <label className="clinical-field" key={id}>
                <strong>{title}</strong><span>{hint}</span>
                <textarea rows={3} maxLength={4000} value={draft[id]} placeholder="Sin información registrada" onChange={(e) => setDraft((old) => ({ ...old, [id]: e.target.value }))}/>
              </label>)}</div>
              <div className="clinical-form-footer"><span><Clock size={15}/> {history.updated_by ? `Actualizado por ${history.updated_by} · ${stamp(history.updated_at)}` : 'Sin antecedentes registrados'}</span>
                <div className="clinical-form-buttons"><button type="button" className="btn btn-secondary" disabled={!dirty || pending} onClick={() => { void reloadHistory().catch((error: unknown) => setFlash({ kind: 'bad', text: error instanceof Error ? error.message : 'No se pudo actualizar.' })) }}><RotateCcw size={16}/> Descartar</button>
                  <button type="submit" className="btn btn-primary" disabled={!dirty || pending}>{pending ? <LoaderCircle size={17} className="spin"/> : <Check size={17}/>} Guardar antecedentes</button></div></div>
            </form>}
            {tab === 'notes' && <div className="clinical-notes-area">
              <div className="clinical-section-title"><div><h3>Evoluciones clínicas</h3><p>Cada nota queda asociada a una atención y su texto original se conserva.</p></div></div>
              <form className="clinical-note-composer" onSubmit={(e) => { void saveNote(e) }}>
                <label className="clinical-field"><strong>Atención asociada</strong><span>Se permiten evoluciones de atenciones iniciadas o finalizadas.</span>
                  <select value={appointmentId} onChange={(e) => setAppointmentId(e.target.value)} disabled={!appointments.length}>
                    {appointments.length ? appointments.map((a) => <option key={a.id} value={a.id}>{stamp(a.start_at)} · {a.status === 'COMPLETED' ? 'Finalizada' : 'En atención'}</option>) : <option value="">No hay atenciones elegibles</option>}
                  </select></label>
                <label className="clinical-field"><strong>Nota de evolución</strong><span>Describe hallazgos, procedimientos, indicaciones y decisiones clínicas.</span>
                  <textarea rows={5} maxLength={12000} placeholder="Registrar evolución clínica…" value={noteText} onChange={(e) => setNoteText(e.target.value)} /></label>
                <div className="clinical-form-footer"><small>Las evoluciones no se eliminan ni sobrescriben. Para corregir una nota se incorpora una rectificación.</small>
                  <button className="btn btn-primary" type="submit" disabled={!appointmentId || !noteText.trim() || pending}><Stethoscope size={17}/> Registrar evolución</button></div>
              </form>
              <div className="clinical-note-stream">{!notes.length ? <div className="clinical-empty"><ClipboardPenLine size={25}/><p>Aún no se han registrado evoluciones en esta sucursal.</p></div> : notes.map((n) =>
                <article className="clinical-note" key={n.id}>
                  <div className="clinical-note-head"><span className="clinical-note-icon"><ClipboardPenLine size={17}/></span><div><strong>{n.author}</strong><small>{stamp(n.created_at)}</small></div><span className="clinical-note-tag">Registro original</span></div>
                  <p className="clinical-note-content">{n.content}</p>
                  {n.amendments.map((a) => <div className="clinical-amendment" key={a.id}><strong><PencilLine size={15}/> Rectificación · {a.amended_by}</strong><small>{stamp(a.created_at)} · {a.reason}</small><p>{a.correction}</p></div>)}
                  {amendId === n.id ? <form className="clinical-amend-form" onSubmit={(e) => { void saveAmendment(e) }}>
                    <label className="clinical-field"><strong>Motivo de corrección</strong><input required maxLength={500} value={amendReason} onChange={(e) => setAmendReason(e.target.value)} placeholder="Ej. Corrección de transcripción"/></label>
                    <label className="clinical-field"><strong>Texto de rectificación</strong><textarea required rows={3} maxLength={12000} value={amendText} onChange={(e) => setAmendText(e.target.value)}/></label>
                    <div className="clinical-amend-actions"><button type="button" className="btn btn-secondary btn-small" onClick={() => setAmendId('')}>Cancelar</button><button className="btn btn-primary btn-small" disabled={!amendReason.trim() || !amendText.trim() || pending} type="submit">Guardar rectificación</button></div>
                  </form> : <button className="clinical-amend-trigger" type="button" onClick={() => { setAmendId(n.id); setAmendReason(''); setAmendText('') }}><PencilLine size={15}/> Agregar rectificación</button>}
                </article>)}
              </div>
            </div>}
            {tab === 'audit' && <div className="clinical-audit-area"><div className="clinical-section-title"><div><h3>Trazabilidad de antecedentes</h3><p>Registro de quién modificó los antecedentes y qué campos se actualizaron.</p></div></div>
              {!audit.length ? <div className="clinical-empty"><History size={24}/><p>Sin modificaciones clínicas registradas.</p></div> :
                <div className="clinical-audit-stream">{audit.map((a) => <div className="clinical-audit-entry" key={a.id}><span className="clinical-audit-circle"><History size={16}/></span><div><strong>{a.changed_by}</strong><small>{stamp(a.created_at)}</small><p>Campos actualizados: {a.changed_fields.map((k) => SECTIONS.find((s) => s.id === k)?.title || k).join(', ')}</p></div></div>)}</div>}
            </div>}
          </>}
      </section>
    </div>
  </div>
}

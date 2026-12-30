import { useCallback, useEffect, useMemo, useState, type FormEvent } from 'react'
import {
  AlertCircle, ArrowRight, BadgeCheck, CalendarDays, Check, CheckCircle2, ChevronRight,
  Clock3, FileText, History, Info, LoaderCircle, Plus, Printer, RefreshCw,
  ShieldCheck, Tag, Wallet, X, CircleDollarSign, LockKeyhole, Send,
} from 'lucide-react'
import * as api from '../lib/api'
import '../estimate_tariff_styles.css'
import type { Estimate, EstimateDraft, EstimateLine, EstimateStatus, TreatmentPlanEntry } from '../types'

const labelStatus: Record<EstimateStatus, string> = {
  DRAFT: 'Borrador', ISSUED: 'Emitido', ACCEPTED: 'Aceptado', REJECTED: 'Rechazado', VOIDED: 'Anulado',
}
const money = (n: number) => new Intl.NumberFormat('es-CL', {
  style: 'currency', currency: 'CLP', maximumFractionDigits: 0,
}).format(n)
const stamp = (date: string) => {
  const d = new Date(date)
  return Number.isNaN(d.getTime()) ? date : new Intl.DateTimeFormat('es-CL', {
    dateStyle: 'medium', timeStyle: 'short', timeZone: 'America/Santiago',
  }).format(d)
}
const errorText = (e: unknown) => e instanceof Error ? e.message : 'No fue posible completar la operación.'

type DraftLine = Pick<EstimateLine, 'id' | 'quantity' | 'unit_price'>
type FormState = {
  valid_until: string; notes: string; discount_amount: number; lines: DraftLine[]
}
type Decision = 'ISSUED' | 'ACCEPTED' | 'REJECTED' | 'VOIDED'

function fromEstimate(e: Estimate): FormState {
  return {
    valid_until: e.valid_until, notes: e.notes, discount_amount: e.discount_amount,
    lines: e.lines.map(x => ({ id: x.id, quantity: x.quantity, unit_price: x.unit_price })),
  }
}
function Stat({ title, value, sub }: { title: string; value: string; sub?: string }) {
  return <div className="es-stat"><small>{title}</small><strong>{value}</strong>{sub && <span>{sub}</span>}</div>
}

/** Entrada CLP entera: el cero inicial es solo un placeholder, nunca se antepone al monto. */
function CLPInput({ value, max, label, disabled, onChange }: {
  value: number; max: number; label: string; disabled: boolean; onChange: (value: number) => void
}) {
  return <div className="es-price-input">
    <span aria-hidden="true">$</span>
    <input
      type="text"
      inputMode="numeric"
      autoComplete="off"
      aria-label={label}
      maxLength={String(max).length + 3}
      disabled={disabled}
      value={value === 0 ? '' : String(value)}
      placeholder="0"
      onFocus={event => event.currentTarget.select()}
      onChange={event => {
        const raw = event.currentTarget.value
        // CLP utiliza enteros: se permiten separadores de miles, pero no negativos ni decimales.
        if (raw.includes('-') || raw.includes(',')) return
        const digits = raw.replace(/\D/g, '')
        const parsed = digits.length ? Number(digits) : 0
        if (Number.isSafeInteger(parsed) && parsed <= max) onChange(parsed)
      }}
    />
  </div>
}

export default function EstimateWorkspace({ branchId, branchName, patientId, patientName }: {
  branchId: string; branchName: string; patientId: string; patientName: string
}) {
  const [list, setList] = useState<Estimate[]>([])
  const [plans, setPlans] = useState<TreatmentPlanEntry[]>([])
  const [selectedId, setSelectedId] = useState('')
  const [draft, setDraft] = useState<FormState | null>(null)
  const [loading, setLoading] = useState(true)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [success, setSuccess] = useState('')
  const [createOpen, setCreateOpen] = useState(false)
  const [planId, setPlanId] = useState('')
  const [decision, setDecision] = useState<Decision | null>(null)
  const [reason, setReason] = useState('')
  const [decisionMethod, setDecisionMethod] = useState('IN_PERSON')
  const [decisionReference, setDecisionReference] = useState('')
  const [historyOpen, setHistoryOpen] = useState(false)
  const [tariffOptions, setTariffOptions] = useState<api.EstimateTariffOption[]>([])
  const [tariffSelection, setTariffSelection] = useState<Record<string, string>>({})
  const [tariffLoading, setTariffLoading] = useState(false)
  const [tariffError, setTariffError] = useState('')

  const selected = list.find(x => x.id === selectedId) || null
  const eligiblePlans = plans.filter(p => ['DRAFT', 'ACTIVE'].includes(p.status) && p.items.some(x => ['PENDING', 'IN_PROGRESS'].includes(x.status)))
  const overview = useMemo(() => ({
    total: list.length, issued: list.filter(x => x.status === 'ISSUED').length,
    accepted: list.filter(x => x.status === 'ACCEPTED').length,
  }), [list])

  const subtotal = useMemo(() => {
    if (!draft) return 0
    return draft.lines.reduce((sum, line) => sum + (line.quantity || 0) * (line.unit_price || 0), 0)
  }, [draft])
  const total = subtotal - (draft?.discount_amount || 0)
  const dirty = !!selected && !!draft && JSON.stringify(draft) !== JSON.stringify(fromEstimate(selected))
  const canIssue = !!selected && selected.status === 'DRAFT' && !dirty &&
    selected.lines.length > 0 && selected.lines.every(x => x.unit_price > 0) &&
    selected.total > 0 && selected.valid_until >= new Date().toLocaleDateString('en-CA', { timeZone: 'America/Santiago' })

  const reloadTariffs = useCallback(async () => {
    setTariffLoading(true); setTariffError('')
    try {
      const response = await api.estimateCatalogTariffs(branchId, patientId)
      setTariffOptions(response.results)
    } catch (err) {
      setTariffOptions([])
      setTariffError(errorText(err))
    } finally { setTariffLoading(false) }
  }, [branchId, patientId])
  useEffect(() => { void reloadTariffs() }, [reloadTariffs])

  const load = useCallback(async (preferred?: string) => {
    setLoading(true); setError('')
    try {
      const [response, treatments] = await Promise.all([
        api.estimates(branchId, patientId), api.treatmentOverview(branchId, patientId),
      ])
      setList(response.estimates)
      setPlans(treatments.plans)
      setSelectedId(previous => {
        const target = preferred || previous
        return response.estimates.some(x => x.id === target) ? target : (response.estimates[0]?.id || '')
      })
    } catch (err) { setError(errorText(err)) }
    finally { setLoading(false) }
  }, [branchId, patientId])
  useEffect(() => { void load() }, [load])
  useEffect(() => {
    setDraft(selected ? fromEstimate(selected) : null)
    setHistoryOpen(false)
    setTariffSelection({})
  }, [selected?.id, selected?.version])

  async function create(e: FormEvent) {
    e.preventDefault()
    if (!planId || busy) return
    setBusy(true); setError(''); setSuccess('')
    try {
      const result = await api.createEstimate(branchId, patientId, planId)
      await load(result.id)
      setCreateOpen(false); setPlanId('')
      setSuccess(`Presupuesto ${result.number} creado. Completa los precios para emitir.`)
    } catch (err) { setError(errorText(err)) }
    finally { setBusy(false) }
  }

  async function saveDraft(e?: FormEvent) {
    e?.preventDefault()
    if (!selected || !draft || busy || selected.status !== 'DRAFT') return
    setBusy(true); setError(''); setSuccess('')
    try {
      const payload: EstimateDraft = { ...draft, expected_version: selected.version }
      const updated = await api.saveEstimate(branchId, patientId, selected.id, payload)
      setList(old => old.map(x => x.id === updated.id ? updated : x))
      setDraft(fromEstimate(updated))
      setSuccess('Borrador guardado. Los importes y su autor quedaron registrados.')
    } catch (err) { setError(err instanceof api.ApiError && err.status === 409 ?
      `${errorText(err)} Actualiza la ficha y vuelve a editar.` : errorText(err)) }
    finally { setBusy(false) }
  }

  async function applyDecision() {
    if (!selected || !decision || busy) return
    setBusy(true); setError(''); setSuccess('')
    try {
      const updated = await api.estimateStatus(branchId, patientId, selected.id, selected.version,
        decision, reason, decisionMethod, decisionReference)
      setList(old => old.map(x => x.id === updated.id ? updated : x))
      setDraft(fromEstimate(updated))
      setDecision(null); setReason(''); setDecisionReference('')
      setSuccess(decision === 'ACCEPTED' ? 'Aceptación informada registrada. Esto no constituye firma digital.' :
        'Estado actualizado y registrado en el historial.')
    } catch (err) { setError(err instanceof api.ApiError && err.status === 409 ?
      `${errorText(err)} Actualiza y vuelve a intentarlo.` : errorText(err)) }
    finally { setBusy(false) }
  }

  async function applyTariff(lineId: string) {
    if (!selected || selected.status !== 'DRAFT' || busy) return
    const tariffId = tariffSelection[lineId]
    if (!tariffId) return
    if (dirty) {
      setError('Guarda primero los cambios pendientes antes de aplicar un arancel.')
      return
    }
    setBusy(true); setError(''); setSuccess('')
    try {
      const updated = await api.applyEstimateTariff(
        branchId, patientId, selected.id, selected.version, lineId, tariffId)
      setList(old => old.map(x => x.id === updated.id ? updated : x))
      setDraft(fromEstimate(updated))
      setSuccess('Arancel vigente aplicado y registrado en el historial del presupuesto.')
    } catch (err) {
      setError(err instanceof api.ApiError && err.status === 409 ?
        `${errorText(err)} Actualiza el presupuesto antes de continuar.` : errorText(err))
    } finally { setBusy(false) }
  }

  const updateLine = (id: string, values: Partial<DraftLine>) =>
    setDraft(old => old ? { ...old, lines: old.lines.map(x => x.id === id ? { ...x, ...values } : x) } : old)

  function openDecision(value: Decision) {
    setDecision(value); setReason(''); setDecisionMethod('IN_PERSON'); setDecisionReference('')
    setError(''); setSuccess('')
  }

  return <div className="es-page">
    <header className="es-hero">
      <div className="es-icon"><FileText size={25}/></div>
      <div className="es-hero-copy"><span className="es-eyebrow">GESTIÓN COMERCIAL · ETAPA 1.0</span>
        <h3>Presupuestos odontológicos</h3>
        <p>Desde los planes de tratamiento hasta la propuesta económica, con montos auditables y condiciones claras.</p>
      </div>
      <button className="btn btn-secondary" type="button" disabled={busy || loading} onClick={() => {
        if (dirty && !window.confirm('Hay cambios sin guardar. ¿Actualizar de todos modos?')) return
        void load(selectedId)
        void reloadTariffs()
      }}><RefreshCw size={16}/> Actualizar</button>
    </header>
    {error && <div role="alert" className="es-alert es-alert-error"><AlertCircle size={18}/>{error}</div>}
    {success && <div role="status" className="es-alert es-alert-good"><CheckCircle2 size={18}/>{success}</div>}

    <div className="es-stats">
      <Stat title="Presupuestos" value={String(overview.total)} sub="Documentos del paciente" />
      <Stat title="En evaluación" value={String(overview.issued)} sub="Pendientes de respuesta" />
      <Stat title="Aceptados" value={String(overview.accepted)} sub="Conformidad informada" />
    </div>

    {loading ? <div className="es-loading"><LoaderCircle className="spin" size={22}/> Cargando presupuestos…</div> :
      <div className="es-layout">
        <aside className="es-sidebar">
          <div className="es-side-head"><div><span className="es-eyebrow">DOCUMENTOS</span><h4>Presupuestos</h4></div>
            <button title="Crear presupuesto" type="button" className="es-round-add" onClick={() => { setCreateOpen(!createOpen); setPlanId(eligiblePlans[0]?.id || '') }}><Plus size={19}/></button></div>
          {createOpen && <form className="es-create" onSubmit={e => void create(e)}>
            <label>Plan de tratamiento
              <select required value={planId} onChange={e => setPlanId(e.target.value)}>
                <option value="">Seleccionar plan</option>
                {eligiblePlans.map(p => <option key={p.id} value={p.id}>{p.title}</option>)}
              </select>
            </label>
            {!eligiblePlans.length && <small>No hay planes con procedimientos pendientes. Créalo desde Tratamientos.</small>}
            <div className="es-inline-actions"><button type="button" className="btn btn-secondary btn-small" onClick={() => setCreateOpen(false)}>Cancelar</button>
              <button type="submit" className="btn btn-primary btn-small" disabled={!planId || busy}>{busy ? <LoaderCircle className="spin" size={14}/> : <Plus size={14}/>} Crear</button></div>
          </form>}
          <div className="es-doc-list">{!list.length ? <div className="es-empty-small"><FileText size={26}/><strong>Sin presupuestos</strong><span>Crea uno a partir de un plan de tratamiento.</span></div> :
            list.map(estimate => <button type="button" key={estimate.id}
              className={`es-doc ${selectedId === estimate.id ? 'es-doc-selected' : ''}`}
              onClick={() => { if (dirty && !window.confirm('Perderá los cambios sin guardar. ¿Continuar?')) return; setSelectedId(estimate.id) }}>
              <div><strong>{estimate.number}</strong><ChevronRight size={16}/></div>
              <span className={`es-status es-${estimate.status.toLowerCase()}`}>{labelStatus[estimate.status]}</span>
              <small>{estimate.plan_title}</small>
              <p>{money(estimate.total)}</p>
            </button>)}
          </div>
          <div className="es-aside-foot"><ShieldCheck size={16}/><span>Importes en CLP y acceso clínico autorizado.</span></div>
        </aside>

        <main className="es-content">
          {!selected || !draft ? <div className="es-empty-main"><FileText size={36}/><h4>Prepara la propuesta económica</h4><p>Selecciona un presupuesto existente o crea uno desde un plan clínico.</p></div> : <>
            <div className="es-heading"><div>
              <span className="es-eyebrow">DOCUMENTO · {selected.number}</span>
              <h4>{selected.plan_title}</h4>
              <p><span className={`es-status es-${selected.status.toLowerCase()}`}>{labelStatus[selected.status]}</span>
                <span>Creado por {selected.created_by} · {stamp(selected.created_at)}</span></p>
            </div><button className="btn btn-secondary" type="button" onClick={() => window.print()} disabled={selected.status === 'DRAFT'}><Printer size={16}/> Imprimir / PDF</button></div>

            <form onSubmit={e => void saveDraft(e)}>
              <div className="es-section-title"><div><h5>Detalle de procedimientos</h5><p>Precios en CLP. Puedes aplicarlos desde el arancel vigente de la sucursal o ingresarlos manualmente.</p></div><Tag size={19}/></div>
              {selected.status === 'DRAFT' && <div className="es-tariff-note">
                <Info size={15}/><span>Elige una prestación para cada procedimiento. No se asigna por nombre automáticamente. El precio queda guardado como valor histórico.</span>
                {tariffLoading && <LoaderCircle size={15} className="spin"/>}
              </div>}
              {selected.status === 'DRAFT' && tariffError && <div className="es-tariff-warning" role="alert">No se pudo consultar el catálogo: {tariffError}</div>}

              <div className="es-table-wrap"><table className="es-table"><thead><tr><th>Procedimiento</th><th>Unidades</th><th>Valor unitario</th><th>Subtotal</th></tr></thead>
                <tbody>{selected.lines.map((item, index) => {
                  const current = draft.lines.find(x => x.id === item.id) || item
                  return <tr key={item.id}><td><strong>{String(index+1).padStart(2,'0')}. {item.description}</strong>
                    <small>{item.tooth_code ? `Pieza ${item.tooth_code} · ` : ''}Desde plan de tratamiento</small>
                    {selected.status === 'DRAFT' && <div className="es-tariff-row">
                      <select aria-label={`Prestación para ${item.description}`} value={tariffSelection[item.id] || ''}
                        disabled={busy || tariffLoading || !tariffOptions.length}
                        onChange={e => setTariffSelection(old => ({...old, [item.id]: e.target.value}))}>
                        <option value="">{tariffLoading ? 'Cargando aranceles…' : tariffOptions.length ? 'Seleccionar prestación' : 'Sin arancel vigente'}</option>
                        {tariffOptions.map(t => <option key={t.id} value={t.id}>{t.service_code} · {t.service_name} — {money(t.price_clp)}</option>)}
                      </select>
                      <button type="button" className="btn btn-secondary btn-small" disabled={busy || !tariffSelection[item.id] || dirty}
                        onClick={() => void applyTariff(item.id)}>Aplicar arancel</button>
                    </div>}
                    </td>
                    <td><input type="number" min={1} max={50} step={1} className="es-input-small" value={current.quantity}
                      aria-label={`Unidades: ${item.description}`} disabled={selected.status !== 'DRAFT' || busy}
                      onChange={e => updateLine(item.id, {quantity: Number(e.target.value)})}/></td>
                    <td><CLPInput value={current.unit_price} max={1000000000}
                      label={`Precio unitario: ${item.description}`} disabled={selected.status !== 'DRAFT' || busy}
                      onChange={unit_price => updateLine(item.id, { unit_price })}/></td>
                    <td className="es-line-total">{money(current.quantity * current.unit_price)}</td></tr>
                })}</tbody></table></div>

              <div className="es-settings"><div className="es-conditions">
                <label><span><CalendarDays size={15}/> Válido hasta</span><input type="date" required value={draft.valid_until} disabled={selected.status !== 'DRAFT' || busy}
                  onChange={e => setDraft(old => old ? {...old, valid_until: e.target.value} : old)}/></label>
                <label><span><FileText size={15}/> Observaciones y condiciones</span><textarea rows={3} maxLength={2500}
                  placeholder="Indica las condiciones de esta propuesta…" value={draft.notes} disabled={selected.status !== 'DRAFT' || busy}
                  onChange={e => setDraft(old => old ? {...old, notes: e.target.value} : old)}/></label>
                <p className="es-help"><Info size={14}/> Los impuestos, prestaciones y coberturas deben revisarse según las condiciones de la clínica. No se calculan automáticamente.</p>
              </div><div className="es-total-card">
                  <h5>Resumen económico</h5>
                  <div><span>Subtotal</span><strong>{money(subtotal)}</strong></div>
                  <label><span>Descuento (CLP)</span><CLPInput value={draft.discount_amount} max={2000000000}
                    label="Descuento en pesos chilenos" disabled={selected.status !== 'DRAFT' || busy}
                    onChange={discount_amount => setDraft(old => old ? {...old, discount_amount} : old)}/></label>
                  <div className="es-grand-total"><span>Total del presupuesto</span><strong>{money(total)}</strong></div>
                  <small>Valor referencial del presupuesto. No registra pagos.</small>
                </div></div>
              {selected.status === 'DRAFT' && <div className="es-bottom-bar"><span>{dirty ? 'Cambios pendientes de guardar' : `Borrador guardado · Versión ${selected.version}`}</span>
                <div><button type="button" className="btn btn-secondary" disabled={busy || !dirty} onClick={() => setDraft(fromEstimate(selected))}>Descartar</button>
                  <button type="submit" className="btn btn-secondary" disabled={!dirty || busy}><Check size={16}/> Guardar borrador</button>
                  <button type="button" className="btn btn-primary" disabled={!canIssue || busy}
                    title={dirty ? 'Guarda los cambios antes de emitir' : 'Emitir propuesta con los precios actuales'}
                    onClick={() => openDecision('ISSUED')}><Send size={16}/> Emitir presupuesto</button></div></div>}
            </form>

            {selected.status === 'ISSUED' && <div className="es-issued-actions"><div><LockKeyhole size={18}/><span><strong>Documento emitido.</strong> Los valores están bloqueados. Puedes registrar la respuesta informada del paciente.</span></div>
              <div><button type="button" className="btn btn-secondary" onClick={() => openDecision('REJECTED')}>Rechazar</button>
                <button type="button" className="btn btn-primary" onClick={() => openDecision('ACCEPTED')}><BadgeCheck size={16}/> Registrar aceptación</button></div></div>}
            {(selected.status === 'DRAFT' || selected.status === 'ISSUED') && <button type="button" className="es-void-button"
              disabled={busy} onClick={() => openDecision('VOIDED')}>Anular este presupuesto con justificación</button>}
            {selected.status === 'ACCEPTED' && <div className="es-final-banner"><BadgeCheck size={20}/><div><strong>Aceptación informada registrada</strong>
              <p>Registro interno de la clínica. No equivale a una firma electrónica ni a consentimiento informado clínico.</p></div></div>}
            {['REJECTED','VOIDED'].includes(selected.status) && <div className="es-final-banner es-final-muted"><Info size={20}/><span>Presupuesto cerrado. El historial conserva sus valores y decisiones.</span></div>}

            <section className="es-history"><button type="button" onClick={() => setHistoryOpen(!historyOpen)}><History size={17}/>
              Historial y trazabilidad <span>{selected.events.length} eventos</span><ChevronRight size={16} className={historyOpen ? 'es-turn' : ''}/></button>
              {historyOpen && <div className="es-events">{selected.events.map(ev => <div key={ev.id} className="es-event"><span className="es-event-dot"/><div><strong>{({CREATED:'Borrador creado', UPDATED:'Montos actualizados', ISSUED:'Presupuesto emitido', ACCEPTED:'Aceptación informada', REJECTED:'Rechazado', VOIDED:'Anulado'} as Record<string,string>)[ev.action] || ev.action}</strong>
                <small>{ev.author} · {stamp(ev.created_at)}</small><p>{ev.reason}</p>
                <small>Total registrado: {money(Number(ev.snapshot.total || 0))}</small></div></div>)}</div>}
            </section>

            <article className="es-print" aria-hidden="true">
              <div className="es-print-head"><div><small>{branchName}</small><h2>PRESUPUESTO ODONTOLÓGICO</h2><p>Documento informativo · Sin firma electrónica</p></div><div><strong>{selected.number}</strong><p>{labelStatus[selected.status]}</p></div></div>
              <div className="es-print-details"><p><strong>Paciente:</strong> {patientName}</p><p><strong>Sucursal:</strong> {branchName}</p><p><strong>Plan:</strong> {selected.plan_title}</p><p><strong>Fecha de emisión:</strong> {selected.issued_at ? stamp(selected.issued_at) : 'No emitido'}</p><p><strong>Vigencia:</strong> {selected.valid_until}</p></div>
              <table><thead><tr><th>Procedimiento</th><th>Cant.</th><th>Valor unitario</th><th>Total</th></tr></thead><tbody>
                {selected.lines.map(row => <tr key={row.id}><td>{row.description}{row.tooth_code ? ` — Pieza ${row.tooth_code}` : ''}</td><td>{row.quantity}</td><td>{money(row.unit_price)}</td><td>{money(row.line_total)}</td></tr>)}
              </tbody></table><div className="es-print-total"><p>Subtotal: {money(selected.subtotal)}</p><p>Descuento: {money(selected.discount_amount)}</p><h3>Total: {money(selected.total)}</h3></div>
              {selected.notes && <div className="es-print-notes"><strong>Condiciones</strong><p>{selected.notes}</p></div>}
              <footer>Los impuestos, coberturas y condiciones de pago deben confirmarse con la clínica. Este documento no acredita un pago ni consentimiento informado. Registro interno del DIS.</footer>
            </article>
          </>}
        </main>
      </div>}

    {decision && selected && <div className="es-overlay" onMouseDown={e => { if (e.target === e.currentTarget && !busy) setDecision(null) }}>
      <section className="es-dialog" role="dialog" aria-modal="true" aria-labelledby="es-dialog-title"><div className="es-dialog-head"><div><span className="es-eyebrow">CONFIRMACIÓN · {selected.number}</span>
        <h4 id="es-dialog-title">{({ISSUED:'Emitir presupuesto',ACCEPTED:'Registrar aceptación',REJECTED:'Registrar rechazo',VOIDED:'Anular presupuesto'} as Record<Decision,string>)[decision]}</h4></div>
        <button type="button" aria-label="Cerrar" disabled={busy} onClick={() => setDecision(null)}><X size={19}/></button></div>
        <div className="es-dialog-info"><CircleDollarSign size={20}/><div><small>Total registrado</small><strong>{money(selected.total)}</strong></div></div>
        <p>{decision === 'ISSUED' ? 'La emisión bloquea definitivamente los valores de este documento. Si cambia el plan, deberá generar otro presupuesto.' :
          decision === 'ACCEPTED' ? 'Registra solo la respuesta comunicada por el paciente. Esta acción NO constituye firma ni consentimiento clínico.' :
          'La decisión quedará guardada en la bitácora, sin borrar el documento.'}</p>
        {decision === 'ACCEPTED' && <><label>Canal de comunicación
          <select value={decisionMethod} onChange={e => setDecisionMethod(e.target.value)}><option value="IN_PERSON">Presencial</option><option value="PHONE">Teléfono</option><option value="EMAIL">Correo electrónico</option><option value="OTHER">Otro</option></select></label>
          <label>Referencia de la constancia <span>(obligatoria)</span><input maxLength={200} value={decisionReference} onChange={e => setDecisionReference(e.target.value)}
            placeholder="Ej.: conversación presencial, registro 001"/></label></>}
        <label>Motivo / observación {decision !== 'ISSUED' ? '(obligatorio)' : '(opcional)'}
          <textarea rows={4} maxLength={1500} value={reason} onChange={e => setReason(e.target.value)} placeholder="Deja una constancia clara…"/></label>
        <div className="es-dialog-actions"><button type="button" className="btn btn-secondary" disabled={busy} onClick={() => setDecision(null)}>Volver</button>
          <button type="button" className="btn btn-primary" disabled={busy || (decision !== 'ISSUED' && reason.trim().length < 8) ||
            (decision === 'ACCEPTED' && decisionReference.trim().length < 5)} onClick={() => void applyDecision()}>
            {busy ? <LoaderCircle size={16} className="spin"/> : <Check size={16}/>} Confirmar</button></div>
      </section></div>}
    <p className="es-security-note"><ShieldCheck size={16}/> Los presupuestos emitidos son inmutables. Este módulo no procesa pagos, firmas digitales ni genera decisiones clínicas automáticas.</p>
  </div>
}

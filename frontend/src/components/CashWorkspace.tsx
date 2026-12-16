import { useCallback, useEffect, useMemo, useState, type FormEvent } from 'react'
import { AlertCircle, ArrowDownCircle, BadgeCheck, Banknote, CalendarCheck, CheckCircle2, CircleDollarSign, History, LoaderCircle, LockKeyhole, RefreshCw, ShieldCheck, Wallet, X } from 'lucide-react'
import * as api from '../lib/api'
import type { CashOverview, CashMethod, CashPayment, CashReceivable } from '../types'

const clp = (v: number) => new Intl.NumberFormat('es-CL', { style: 'currency', currency: 'CLP', maximumFractionDigits: 0 }).format(v)
const stamp = (v: string) => new Intl.DateTimeFormat('es-CL', { timeZone: 'America/Santiago', dateStyle: 'short', timeStyle: 'short' }).format(new Date(v))
const methodLabel: Record<CashMethod, string> = { CASH: 'Efectivo', TRANSFER: 'Transferencia', CARD: 'Tarjeta' }
function CLPField({ label, value, onChange, required = true }: { label: string; value: string; onChange: (s: string) => void; required?: boolean }) {
  return <label className="field"><span>{label} · CLP</span><div className="cash-money"><span>$</span><input type="text" inputMode="numeric" required={required} value={value} onFocus={e => e.currentTarget.select()} placeholder="0" onChange={e => {
    if (/^\d{0,10}$/.test(e.target.value)) onChange(e.target.value)
  }}/></div></label>
}
function Flash({ text, error }: { text: string; error?: boolean }) {
  return <div className={error ? 'cash-alert cash-alert-error' : 'cash-alert'} role={error ? 'alert' : 'status'}>
    {error ? <AlertCircle size={17} /> : <CheckCircle2 size={17} />}{text}</div>
}

export default function CashWorkspace({ branchId, branchName, isAdmin }: { branchId: string; branchName: string; isAdmin: boolean }) {
  const [data, setData] = useState<CashOverview | null>(null)
  const [loading, setLoading] = useState(true)
  const [busy, setBusy] = useState(false)
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')
  const [tab, setTab] = useState<'receivables' | 'movements' | 'sessions'>('receivables')
  const [dialog, setDialog] = useState<'open' | 'pay' | 'close' | 'void' | null>(null)
  const [opening, setOpening] = useState('0')
  const [declared, setDeclared] = useState('0')
  const [note, setNote] = useState('')
  const [selected, setSelected] = useState<CashReceivable | null>(null)
  const [selectedPayment, setSelectedPayment] = useState<CashPayment | null>(null)
  const [amount, setAmount] = useState('')
  const [method, setMethod] = useState<CashMethod>('CASH')
  const [reference, setReference] = useState('')
  const [clientToken, setClientToken] = useState('')

  const load = useCallback(async () => {
    setLoading(true)
    try { setData(await api.cashOverview(branchId)); setError('') }
    catch (err) { setError(err instanceof Error ? err.message : 'No fue posible cargar caja.') }
    finally { setLoading(false) }
  }, [branchId])
  useEffect(() => { void load() }, [load])
  const receivables = data?.receivables ?? []
  const due = useMemo(() => receivables.reduce((sum, item) => sum + item.balance_clp, 0), [receivables])
  const session = data?.open_session

  function startPayment(item: CashReceivable) {
    setSelected(item); setAmount(String(item.balance_clp)); setMethod('CASH'); setReference('');
    setClientToken(crypto.randomUUID()); setNote(''); setDialog('pay'); setError(''); setNotice('')
  }
  function openDialog(name: 'open' | 'close') {
    setDialog(name); setNote(''); setError(''); setNotice('')
    if (name === 'close') setDeclared(String(data?.summary?.expected_cash_clp ?? 0))
  }
  async function submit(e: FormEvent) {
    e.preventDefault()
    if (!dialog || busy) return
    setBusy(true); setError(''); setNotice('')
    try {
      if (dialog === 'open') {
        await api.cashOpenSession(branchId, Number(opening), note)
        setNotice('Caja abierta correctamente.')
      } else if (dialog === 'close' && session) {
        const result = await api.cashCloseSession(branchId, session.id, Number(declared), note)
        setNotice(`Caja cerrada. Diferencia de efectivo: ${clp(result.difference_cash_clp)}.`)
      } else if (dialog === 'pay' && selected) {
        await api.cashRegisterPayment({ branch: branchId, estimate_id: selected.id,
          amount_clp: Number(amount), method, reference, note, client_token: clientToken })
        setNotice('Abono registrado y saldo actualizado.')
      } else if (dialog === 'void' && selectedPayment) {
        await api.cashVoidPayment(branchId, selectedPayment.id, note)
        setNotice('Movimiento anulado y saldo recalculado.')
      }
      setDialog(null); await load()
    } catch (err) { setError(err instanceof Error ? err.message : 'No fue posible completar la operación.') }
    finally { setBusy(false) }
  }

  return <section className="cash-workspace">
    <div className="page-heading cash-heading"><div><p className="eyebrow">GESTIÓN FINANCIERA · CLP</p><h2>Caja y recaudación</h2><p>{branchName} · Abonos sobre presupuestos aceptados, con trazabilidad por sucursal.</p></div>
      <button type="button" className="btn btn-secondary" onClick={() => void load()}><RefreshCw size={17}/> Actualizar</button></div>
    {error && !dialog && <Flash text={error} error/>}
    {notice && <Flash text={notice}/>}
    <div className="cash-grid">
      <article className="cash-metric"><span className="cash-metric-icon"><Wallet size={20}/></span><small>Saldo pendiente de cobro</small><strong>{clp(due)}</strong><span>Presupuestos aceptados</span></article>
      <article className="cash-metric"><span className="cash-metric-icon"><CircleDollarSign size={20}/></span><small>Recaudado en caja abierta</small><strong>{clp(data?.summary?.total_clp ?? 0)}</strong><span>Incluye todos los medios</span></article>
      <article className="cash-metric"><span className="cash-metric-icon"><Banknote size={20}/></span><small>Efectivo esperado</small><strong>{clp(data?.summary?.expected_cash_clp ?? 0)}</strong><span>Incluye el fondo inicial</span></article>
      <article className="cash-metric"><span className="cash-metric-icon"><LockKeyhole size={20}/></span><small>Estado de caja</small><strong>{session ? 'Abierta' : 'Cerrada'}</strong><span>{session ? `Iniciada ${stamp(session.opened_at)}` : 'Sin caja abierta'}</span></article>
    </div>
    <div className="cash-toolbar">
      <div className="cash-tabbar" role="tablist" aria-label="Secciones de caja">
        <button role="tab" aria-selected={tab==='receivables'} type="button" className={tab==='receivables'?'cash-active':''} onClick={()=>setTab('receivables')}>Cuentas por cobrar</button>
        <button role="tab" aria-selected={tab==='movements'} type="button" className={tab==='movements'?'cash-active':''} onClick={()=>setTab('movements')}>Movimientos</button>
        <button role="tab" aria-selected={tab==='sessions'} type="button" className={tab==='sessions'?'cash-active':''} onClick={()=>setTab('sessions')}>Historial de cajas</button>
      </div>
      {isAdmin && (!session ? <button className="btn btn-primary" type="button" onClick={()=>openDialog('open')}><Wallet size={17}/> Abrir caja</button>
        : <button className="btn btn-secondary" type="button" onClick={()=>openDialog('close')}><CalendarCheck size={17}/> Cerrar y arquear</button>)}
    </div>
    <div className="surface cash-surface">
      {loading ? <div className="loading-inline"><LoaderCircle className="spin" size={18}/> Cargando caja…</div> :
       tab==='receivables' ? <>
        <div className="cash-title"><h3>Presupuestos aceptados</h3><span>{receivables.filter(x=>x.balance_clp>0).length} con saldo</span></div>
        <div className="table-scroll"><table className="data-table"><thead><tr><th>Presupuesto / paciente</th><th>Total</th><th>Abonado</th><th>Saldo</th><th>Acción</th></tr></thead><tbody>
          {receivables.map(item=><tr key={item.id}><td><strong>{item.number}</strong><small className="cash-subline">{item.patient_name}</small></td><td>{clp(item.total_clp)}</td><td>{clp(item.paid_clp)}</td><td><strong>{clp(item.balance_clp)}</strong></td><td><button className="btn btn-primary btn-small" type="button" disabled={!session||item.balance_clp<=0} onClick={()=>startPayment(item)}>{item.balance_clp<=0?'Pagado':'Registrar abono'}</button></td></tr>)}
          {!receivables.length && <tr><td colSpan={5} className="cash-empty">No hay presupuestos aceptados en esta sucursal.</td></tr>}
        </tbody></table></div></> :
       tab==='movements' ? <><div className="cash-title"><h3>Movimientos registrados</h3><span>Últimos 100</span></div><div className="table-scroll"><table className="data-table"><thead><tr><th>Fecha</th><th>Presupuesto</th><th>Medio</th><th>Monto</th><th>Estado</th><th></th></tr></thead><tbody>
         {data?.payments.map(p=><tr key={p.id}><td>{stamp(p.registered_at)}</td><td><strong>{p.estimate_number}</strong><small className="cash-subline">{p.registered_by}</small></td><td>{methodLabel[p.method]}<small className="cash-subline">{p.reference}</small></td><td>{clp(p.amount_clp)}</td><td><span className={`cash-state ${p.status==='ACTIVE'?'cash-ok':'cash-void'}`}>{p.status==='ACTIVE'?'Vigente':'Anulado'}</span></td><td>{isAdmin&&session&&p.status==='ACTIVE'&&p.session_id===session.id&&<button type="button" className="btn btn-secondary btn-small" onClick={()=>{setSelectedPayment(p);setNote('');setDialog('void')}}>Anular</button>}</td></tr>)}
         {!data?.payments.length && <tr><td colSpan={6} className="cash-empty">Todavía no hay movimientos.</td></tr>}
       </tbody></table></div></> : <><div className="cash-title"><h3>Historial de cajas</h3><span>Últimas 30</span></div><div className="table-scroll"><table className="data-table"><thead><tr><th>Apertura</th><th>Responsable</th><th>Estado</th><th>Fondo inicial</th><th>Efectivo esperado</th><th>Declarado</th></tr></thead><tbody>
         {data?.sessions.map(s=><tr key={s.id}><td>{stamp(s.opened_at)}</td><td>{s.opened_by}</td><td><span className={`cash-state ${s.status==='OPEN'?'cash-ok':'cash-void'}`}>{s.status==='OPEN'?'Abierta':'Cerrada'}</span></td><td>{clp(s.opening_cash_clp)}</td><td>{s.expected_cash_clp===null?'—':clp(s.expected_cash_clp)}</td><td>{s.declared_cash_clp===null?'—':clp(s.declared_cash_clp)}</td></tr>)}
         {!data?.sessions.length&&<tr><td colSpan={6} className="cash-empty">Aún no hay cajas registradas.</td></tr>}
       </tbody></table></div></>}
    </div>
    <p className="cash-footnote"><ShieldCheck size={16}/> Registro administrativo interno. No emite boletas, no verifica abonos bancarios ni procesa tarjetas.</p>
    {dialog && <div className="modal-backdrop" role="presentation" onMouseDown={e=>{if(e.target===e.currentTarget&&!busy)setDialog(null)}}>
      <div className="cash-dialog" role="dialog" aria-modal="true" aria-labelledby="cash-dialog-title">
        <div className="cash-dialog-head"><div><p className="eyebrow">CAJA · {branchName}</p><h3 id="cash-dialog-title">{dialog==='open'?'Apertura de caja':dialog==='close'?'Cierre y arqueo':dialog==='void'?'Anular movimiento':'Registrar abono'}</h3></div><button type="button" aria-label="Cerrar" className="icon-button" disabled={busy} onClick={()=>setDialog(null)}><X size={20}/></button></div>
        <form onSubmit={e=>void submit(e)} className="cash-form">
          {dialog==='open'&&<><p>Registra el efectivo inicial disponible en la sucursal.</p><CLPField label="Fondo inicial" value={opening} onChange={setOpening}/></>}
          {dialog==='close'&&<><p>El efectivo esperado es <strong>{clp(data?.summary?.expected_cash_clp??0)}</strong>. Cuenta el dinero físico e ingresa el valor real.</p><CLPField label="Efectivo declarado" value={declared} onChange={setDeclared}/></>}
          {dialog==='pay'&&selected&&<><div className="cash-pay-context"><strong>{selected.number}</strong><span>{selected.patient_name}</span><small>Saldo disponible: {clp(selected.balance_clp)}</small></div><CLPField label="Monto a abonar" value={amount} onChange={setAmount}/>
            <label className="field"><span>Medio de pago</span><select value={method} onChange={e=>setMethod(e.target.value as CashMethod)}><option value="CASH">Efectivo</option><option value="TRANSFER">Transferencia</option><option value="CARD">Tarjeta</option></select></label>
            {method!=='CASH'&&<label className="field"><span>Referencia de operación</span><input value={reference} required maxLength={100} onChange={e=>setReference(e.target.value)} placeholder="Identificador o comprobante" /></label>}
          </>}
          {dialog==='void'&&<p className="cash-warning"><AlertCircle size={17}/> La anulación no elimina el pago: quedará registrado junto a su motivo. Solo se admiten pagos de cajas abiertas.</p>}
          <label className="field"><span>{dialog==='void'?'Motivo obligatorio':dialog==='close'?'Observación de arqueo':'Observación (opcional)'}</span><textarea value={note} onChange={e=>setNote(e.target.value)} maxLength={500} required={dialog==='void'} rows={3} placeholder={dialog==='void'?'Explica el motivo de la anulación':'Detalle opcional'}/></label>
          {error&&<Flash text={error} error/>}
          <div className="cash-dialog-actions"><button type="button" className="btn btn-secondary" disabled={busy} onClick={()=>setDialog(null)}>Cancelar</button><button className="btn btn-primary" type="submit" disabled={busy||((dialog==='pay'||dialog==='close'||dialog==='open')&&Number(dialog==='pay'?amount:dialog==='close'?declared:opening)<(dialog==='pay'?1:0))}>{busy?<LoaderCircle size={16} className="spin"/>:dialog==='pay'?<ArrowDownCircle size={17}/>:dialog==='void'?<History size={17}/>:<BadgeCheck size={17}/>} Confirmar</button></div>
        </form>
      </div>
    </div>}
  </section>
}

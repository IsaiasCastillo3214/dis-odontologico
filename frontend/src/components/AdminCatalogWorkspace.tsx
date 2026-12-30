import {useCallback, useEffect, useMemo, useState, type FormEvent} from 'react'
import {
  AlertCircle, ArrowRight, BadgeCheck, CalendarRange, CheckCircle2,
  ClipboardPlus, LoaderCircle, Pencil, Plus, RefreshCcw, Search,
  ShieldCheck, Stethoscope, Tag, Wallet, X,
} from 'lucide-react'
import * as api from '../lib/api'
import type {
  AdminBranch, AdminProfessional, AdminSpecialty, AdminService, AdminTariff,
  AdminProfessionalPayload, AdminServicePayload, AdminTariffPayload,
} from '../types'
import Modal from './Modal'
import ProfessionalAgendaEditor, {type AgendaDraft} from './ProfessionalAgendaEditor'

export type CatalogTab = 'professionals' | 'specialties' | 'services' | 'tariffs'

type ModalMode = 'professional' | 'specialty' | 'service' | 'tariff' | null
const todayChile = () => new Intl.DateTimeFormat('en-CA', {
  timeZone: 'America/Santiago', year: 'numeric', month: '2-digit', day: '2-digit',
}).format(new Date())
const currency = (n: number) => new Intl.NumberFormat('es-CL', {
  style: 'currency', currency: 'CLP', maximumFractionDigits: 0,
}).format(n)
const errorText = (err: unknown) => err instanceof Error ? err.message : 'No fue posible completar la operación.'
const parseCLP = (value: string): number | null => {
  const text = value.trim().replace(/\s/g, '').replace(/\$/g, '').replace(/\./g, '')
  if (!/^\d+$/.test(text)) return null
  const n = Number(text)
  return Number.isSafeInteger(n) && n <= 2_000_000_000 ? n : null
}
const blankProfessional = (org: string): AdminProfessionalPayload => ({
  organization: org, user: '', rut: '', profession: 'Cirujano dentista',
  registration_number: '', specialties: [], branches: [], all_branches_access: false,
})
const blankService = (org: string): AdminServicePayload => ({
  organization: org, code: '', name: '', category: '', description: '', default_duration_minutes: 30,
})
const blankTariff = (org: string): AdminTariffPayload => ({
  organization: org, service: '', branch: '', price_clp: 0,
  valid_from: todayChile(), valid_until: null, replace_previous: true,
})

function Input({label, value, onChange, required = false, placeholder = '', maxLength = 160, disabled = false}: {
  label: string; value: string; onChange: (v: string) => void; required?: boolean;
  placeholder?: string; maxLength?: number; disabled?: boolean;
}) {
  return <label className="field"><span>{label}</span><input value={value} onChange={e => onChange(e.target.value)}
    required={required} disabled={disabled} maxLength={maxLength} placeholder={placeholder}/></label>
}

export default function AdminCatalogWorkspace({tab, organizationId, branches, isSuperuser, onChanged}: {
  tab: CatalogTab; organizationId: string; branches: AdminBranch[];
  isSuperuser: boolean; onChanged?: () => void;
}) {
  const [pros, setPros] = useState<AdminProfessional[]>([])
  const [specialties, setSpecialties] = useState<AdminSpecialty[]>([])
  const [services, setServices] = useState<AdminService[]>([])
  const [tariffs, setTariffs] = useState<AdminTariff[]>([])
  const [loading, setLoading] = useState(true)
  const [saving, setSaving] = useState(false)
  const [error, setError] = useState('')
  const [notice, setNotice] = useState('')
  const [search, setSearch] = useState('')
  const [branchFilter, setBranchFilter] = useState('')
  const [editor, setEditor] = useState<ModalMode>(null)
  const [proForm, setProForm] = useState<AdminProfessionalPayload>(blankProfessional(organizationId))
  const [proRecord, setProRecord] = useState<AdminProfessional | null>(null)
  const [agendaDraft, setAgendaDraft] = useState<AgendaDraft[]>([])
  const [proActive, setProActive] = useState(true)
  const [specialtyForm, setSpecialtyForm] = useState({id: '', code: '', name: '', description: '', is_active: true})
  const [serviceForm, setServiceForm] = useState<AdminServicePayload>(blankService(organizationId))
  const [serviceRecord, setServiceRecord] = useState<AdminService | null>(null)
  const [serviceActive, setServiceActive] = useState(true)
  const [tariffForm, setTariffForm] = useState<AdminTariffPayload>(blankTariff(organizationId))
  const [priceInput, setPriceInput] = useState('')
  const [tariffRecord, setTariffRecord] = useState<AdminTariff | null>(null)
  const [tariffActive, setTariffActive] = useState(true)

  const load = useCallback(async () => {
    setLoading(true)
    setError('')
    try {
      const [p, s, c, t] = await Promise.all([
        api.catalogProfessionals(organizationId), api.catalogSpecialties(organizationId),
        api.catalogServices(organizationId), api.catalogTariffs(organizationId),
      ])
      setPros(p); setSpecialties(s.results); setServices(c); setTariffs(t)
    } catch (err) {
      setError(errorText(err))
    } finally {setLoading(false)}
  }, [organizationId])

  useEffect(() => {void load()}, [load])
  useEffect(() => {setSearch(''); setBranchFilter(''); setEditor(null)}, [organizationId, tab])

  const itemsCount = tab === 'professionals' ? pros.length : tab === 'specialties' ? specialties.length
    : tab === 'services' ? services.length : tariffs.length
  const serviceName = (id: string) => services.find(x => x.id === id)?.name || 'Prestación'
  const branchName = (id: string) => branches.find(x => x.id === id)?.name || 'Sucursal'
  const specName = (id: string) => specialties.find(x => x.id === id)?.name || 'Especialidad'
  const filteredPros = useMemo(() => pros.filter(p =>
    `${p.username} ${p.full_name} ${p.registration_number} ${p.profession}`.toLocaleLowerCase('es-CL')
      .includes(search.toLocaleLowerCase('es-CL'))), [pros, search])
  const filteredServices = useMemo(() => services.filter(s =>
    `${s.code} ${s.name} ${s.category}`.toLocaleLowerCase('es-CL')
      .includes(search.toLocaleLowerCase('es-CL'))), [services, search])
  const filteredTariffs = useMemo(() => tariffs.filter(t =>
    (!branchFilter || t.branch === branchFilter) &&
    `${t.service_code} ${t.service_name} ${t.branch_name}`.toLocaleLowerCase('es-CL')
      .includes(search.toLocaleLowerCase('es-CL'))), [tariffs, branchFilter, search])

  function newProfessional() {
    const form = blankProfessional(organizationId)
    const first = pros.find(p => !p.professional_id)
    form.user = first?.user_id || ''
    form.branches = branches.filter(b => b.is_active).slice(0, 1).map(b => b.id)
    setProForm(form); setAgendaDraft([]); setProRecord(null); setProActive(true); setEditor('professional')
  }
  function editProfessional(p: AdminProfessional) {
    setProRecord(p)
    setProForm({organization: organizationId, user: p.user_id, rut: p.rut,
      profession: p.profession, registration_number: p.registration_number,
      specialties: [...p.specialties], branches: [...p.branches],
      all_branches_access: p.all_branches_access})
    setProActive(p.is_active); setAgendaDraft([]); setEditor('professional')
  }
  function editSpecialty(p?: AdminSpecialty) {
    setSpecialtyForm(p ? {...p} : {id: '', code: '', name: '', description: '', is_active: true})
    setEditor('specialty')
  }
  function editService(s?: AdminService) {
    setServiceRecord(s || null)
    setServiceForm(s ? {organization: organizationId, code: s.code, name: s.name,
      category: s.category, description: s.description,
      default_duration_minutes: s.default_duration_minutes} : blankService(organizationId))
    setServiceActive(s?.is_active ?? true); setEditor('service')
  }
  function editTariff(t?: AdminTariff) {
    setTariffRecord(t || null)
    setTariffForm(t ? {organization: organizationId, service: t.service, branch: t.branch,
      price_clp: t.price_clp, valid_from: t.valid_from,
      valid_until: t.valid_until, replace_previous: true} : {
      ...blankTariff(organizationId), service: services.find(s => s.is_active)?.id || '',
      branch: branches.find(b => b.is_active)?.id || '',
    })
    setPriceInput(t ? String(t.price_clp) : '')
    setTariffActive(t?.is_active ?? true)
    setEditor('tariff')
  }
  function toggleSpecialty(id: string) {
    setProForm(form => ({...form, specialties: form.specialties.includes(id) ?
      form.specialties.filter(x => x !== id) : [...form.specialties, id]}))
  }
  function toggleBranch(id: string) {
    setProForm(form => ({...form, branches: form.branches.includes(id) ?
      form.branches.filter(x => x !== id) : [...form.branches, id]}))
  }

  async function submit(e: FormEvent<HTMLFormElement>) {
    e.preventDefault()
    if (saving || !editor) return
    setSaving(true); setError(''); setNotice('')
    try {
      if (editor === 'professional') {
        if (proRecord?.professional_id) {
          const onlyBranches = proRecord.shared_profile && !isSuperuser
          await api.catalogUpdateProfessional(proRecord.professional_id, organizationId,
            onlyBranches ? {
              branches: proForm.branches, all_branches_access: proForm.all_branches_access,
            } : {
              rut: proForm.rut, profession: proForm.profession,
              registration_number: proForm.registration_number,
              specialties: proForm.specialties, branches: proForm.branches,
              all_branches_access: proForm.all_branches_access, is_active: proActive,
            })
        } else {
          if (agendaDraft.some(row => !proForm.all_branches_access && !proForm.branches.includes(row.branch))) {
            throw new Error('La agenda contiene jornadas de una sucursal que ya no está asignada al profesional.')
          }
          const created = await api.catalogCreateProfessional(proForm)
          if (agendaDraft.length && created.professional_id) {
            try {
              for (const row of agendaDraft) {
                await api.createSchedule({branch:row.branch,professional:created.professional_id,
                  weekday:row.weekday,start_time:row.start_time,end_time:row.end_time,
                  valid_from:row.valid_from,valid_until:row.valid_until||null,is_active:true})
              }
            } catch (agendaError) {
              throw new Error(`Perfil profesional creado, pero no se pudo guardar toda la agenda. Reabre el perfil y revisa las jornadas. ${errorText(agendaError)}`)
            }
          }
        }
      } else if (editor === 'specialty') {
        if (specialtyForm.id) {
          await api.catalogUpdateSpecialty(specialtyForm.id, organizationId, {
            name: specialtyForm.name, description: specialtyForm.description,
            is_active: specialtyForm.is_active,
          })
        } else {
          await api.catalogCreateSpecialty({organization: organizationId, code: specialtyForm.code,
            name: specialtyForm.name, description: specialtyForm.description})
        }
      } else if (editor === 'service') {
        if (serviceRecord) {
          await api.catalogUpdateService(serviceRecord.id, organizationId, {
            name: serviceForm.name, category: serviceForm.category,
            description: serviceForm.description,
            default_duration_minutes: serviceForm.default_duration_minutes,
            is_active: serviceActive,
          })
        } else {
          await api.catalogCreateService(serviceForm)
        }
      } else if (editor === 'tariff') {
        if (tariffRecord) {
          await api.catalogUpdateTariff(tariffRecord.id, organizationId, {
            is_active: tariffActive, valid_until: tariffForm.valid_until,
          })
        } else {
          const amount = parseCLP(priceInput)
          if (amount === null) throw new Error('Ingrese un precio válido en pesos chilenos, sin decimales.')
          await api.catalogCreateTariff({...tariffForm, price_clp: amount})
        }
      }
      setEditor(null)
      await load()
      onChanged?.()
      setNotice('Cambios guardados. La operación quedó registrada en la bitácora administrativa.')
    } catch (err) {
      setError(errorText(err))
    } finally {setSaving(false)}
  }

  return <div className="ac-workspace">
    <div className="ac-toolbar">
      <div className="ac-metric"><CheckCircle2 size={17}/><strong>{itemsCount}</strong> {tab === 'professionals' ? 'cuentas odontológicas'
        : tab === 'specialties' ? 'especialidades' : tab === 'services' ? 'prestaciones' : 'aranceles registrados'}</div>
      <div className="ac-actions"><button type="button" className="btn btn-secondary" disabled={loading} onClick={() => void load()}>
        <RefreshCcw size={15} className={loading ? 'spin' : ''}/> Actualizar</button>
        {(tab !== 'specialties' || isSuperuser) && <button type="button" className="btn btn-primary"
          onClick={() => tab === 'professionals' ? newProfessional() : tab === 'specialties' ? editSpecialty()
            : tab === 'services' ? editService() : editTariff()}>
          <Plus size={16}/> {tab === 'professionals' ? 'Crear perfil' : tab === 'specialties' ? 'Nueva especialidad'
            : tab === 'services' ? 'Nueva prestación' : 'Nuevo arancel'}</button>}
      </div>
    </div>
    {notice && <div className="adm-notice adm-success"><BadgeCheck size={17}/>{notice}<button type="button" onClick={() => setNotice('')} aria-label="Cerrar"><X size={14}/></button></div>}
    {error && <div className="adm-notice adm-danger" role="alert"><AlertCircle size={17}/>{error}<button type="button" onClick={() => setError('')} aria-label="Cerrar"><X size={14}/></button></div>}
    {loading && <div className="adm-loading"><LoaderCircle size={18} className="spin"/> Cargando datos de administración…</div>}
    {!loading && <>
      {tab === 'professionals' && <>
        <div className="ac-hint"><Stethoscope size={18}/><span>Para incorporar a un odontólogo, crea primero su cuenta con rol <strong>Odontólogo</strong> en «Usuarios y permisos». Luego activa aquí su perfil profesional.</span></div>
        <div className="adm-search"><Search size={16}/><input aria-label="Buscar profesional" placeholder="Buscar odontólogo, RUT o registro…" value={search} onChange={e => setSearch(e.target.value)}/></div>
        <div className="adm-scroll"><table className="adm-table ac-table"><thead><tr><th>PROFESIONAL</th><th>ESPECIALIDADES</th><th>SUCURSALES</th><th>ESTADO</th><th></th></tr></thead><tbody>
          {filteredPros.map(p => <tr key={p.user_id}><td><div className="ac-person"><strong>{p.full_name}</strong><small>{p.username} · {p.registration_number || 'Sin número de registro'}</small></div></td>
            <td><div className="adm-tags">{p.specialties.length ? p.specialties.map(id => <span className="adm-role" key={id}>{specName(id)}</span>) : <span className="adm-muted">Sin especialidad</span>}</div></td>
            <td className="adm-muted">{p.all_branches_access ? 'Todas' : p.branches.map(branchName).join(', ') || 'Sin asignación'}</td>
            <td><span className={`adm-status ${p.professional_id && p.is_active && p.membership_active && p.user_active ? 'ok' : 'off'}`}><span/>{!p.professional_id ? 'Sin perfil' : p.is_active ? 'Activo' : 'Inactivo'}</span></td>
            <td><button type="button" className="adm-row-action" onClick={() => editProfessional(p)}>{p.professional_id ? 'Configurar' : 'Activar perfil'} <ArrowRight size={14}/></button></td></tr>)}
          {!filteredPros.length && <tr><td colSpan={5} className="adm-empty">No hay profesionales en esta clínica. Crea primero una cuenta con rol Odontólogo.</td></tr>}
        </tbody></table></div>
      </>}
      {tab === 'specialties' && <>
        <div className="ac-hint"><ShieldCheck size={18}/><span>Las especialidades pertenecen al catálogo compartido. Los administradores pueden asignarlas; solo un superadministrador puede crearlas o cambiar sus nombres.</span></div>
        <div className="ac-grid">{specialties.map(s => <article className="ac-card" key={s.id}><div className="ac-card-icon"><Stethoscope size={19}/></div>
          <div><small>{s.code}</small><h4>{s.name}</h4><p>{s.description || 'Especialidad odontológica'}</p></div>
          <div className="ac-card-foot"><span className={`adm-status ${s.is_active ? 'ok' : 'off'}`}><span/>{s.is_active ? 'Activa' : 'Inactiva'}</span>
            {isSuperuser && <button type="button" className="adm-row-action" onClick={() => editSpecialty(s)}>Editar <Pencil size={14}/></button>}</div></article>)}
          {!specialties.length && <p className="adm-empty">No hay especialidades.</p>}
        </div>
      </>}
      {tab === 'services' && <>
        <div className="ac-hint"><ClipboardPlus size={18}/><span>Catálogo propio de {organizationId ? 'esta clínica' : 'la clínica'}. Los precios se asignan por sucursal en «Aranceles».</span></div>
        <div className="adm-search"><Search size={16}/><input aria-label="Buscar prestación" placeholder="Buscar prestación o código…" value={search} onChange={e => setSearch(e.target.value)}/></div>
        <div className="ac-grid">{filteredServices.map(s => <article className="ac-card" key={s.id}><div className="ac-card-icon"><Tag size={19}/></div>
          <div><small>{s.code} · {s.category || 'General'}</small><h4>{s.name}</h4><p>{s.description || 'Sin descripción'}</p><p>Duración sugerida: {s.default_duration_minutes} minutos</p></div>
          <div className="ac-card-foot"><span className={`adm-status ${s.is_active ? 'ok' : 'off'}`}><span/>{s.is_active ? 'Disponible' : 'Inactiva'}</span>
            <button type="button" className="adm-row-action" onClick={() => editService(s)}>Editar <Pencil size={14}/></button></div></article>)}
          {!filteredServices.length && <p className="adm-empty">No se encontraron prestaciones.</p>}
        </div>
      </>}
      {tab === 'tariffs' && <>
        <div className="ac-hint"><Wallet size={18}/><span>Aranceles en CLP y por sucursal. Para cambiar un precio, crea una nueva vigencia: se conserva el valor anterior. Estos valores aún no se aplican automáticamente a los presupuestos.</span></div>
        <div className="ac-filter-row"><div className="adm-search"><Search size={16}/><input aria-label="Buscar arancel" placeholder="Buscar prestación…" value={search} onChange={e => setSearch(e.target.value)}/></div>
          <label className="ac-filter-select"><span>Sucursal</span><select value={branchFilter} onChange={e => setBranchFilter(e.target.value)}><option value="">Todas</option>{branches.map(b => <option key={b.id} value={b.id}>{b.name}</option>)}</select></label></div>
        <div className="adm-scroll"><table className="adm-table ac-table"><thead><tr><th>PRESTACIÓN</th><th>SUCURSAL</th><th>ARANCEL</th><th>VIGENCIA</th><th>ESTADO</th><th></th></tr></thead><tbody>
          {filteredTariffs.map(t => <tr key={t.id}><td><div className="ac-person"><strong>{t.service_name}</strong><small>{t.service_code}</small></div></td>
            <td className="adm-muted">{t.branch_name}</td><td><strong className="ac-price">{currency(t.price_clp)}</strong></td>
            <td className="adm-muted">{t.valid_from} — {t.valid_until || 'Sin término'}</td>
            <td><span className={`adm-status ${t.is_active ? 'ok' : 'off'}`}><span/>{t.is_active ? 'Habilitado' : 'Inactivo'}</span></td>
            <td><button type="button" className="adm-row-action" onClick={() => editTariff(t)}>Configurar <Pencil size={14}/></button></td></tr>)}
          {!filteredTariffs.length && <tr><td colSpan={6} className="adm-empty">No hay aranceles configurados para este filtro.</td></tr>}
        </tbody></table></div>
      </>}
    </>}
    {editor && <Modal title={editor === 'professional' ? (proRecord?.professional_id ? 'Configurar profesional' : 'Crear perfil profesional') :
      editor === 'specialty' ? (specialtyForm.id ? 'Editar especialidad' : 'Crear especialidad') :
      editor === 'service' ? (serviceRecord ? 'Editar prestación' : 'Nueva prestación') :
      tariffRecord ? 'Configurar vigencia del arancel' : 'Nuevo arancel'} eyebrow="ADMINISTRACIÓN 1.1" onClose={() => !saving && setEditor(null)} wide>
      <form className="adm-form" onSubmit={e => void submit(e)}>
        {editor === 'professional' && <>
          {!proRecord?.professional_id && <label className="field"><span>Cuenta con rol Odontólogo</span>
            <select required value={proForm.user} onChange={e => setProForm(f => ({...f, user: e.target.value}))}>
              <option value="">Seleccione una cuenta</option>{pros.filter(p => !p.professional_id).map(p => <option key={p.user_id} value={p.user_id}>{p.full_name} ({p.username})</option>)}
            </select></label>}
          {(proRecord?.shared_profile && !isSuperuser) && <div className="ac-hint">Este profesional trabaja en varias clínicas. Solo puedes editar su asignación de sucursales.</div>}
          <fieldset disabled={Boolean(proRecord?.shared_profile && !isSuperuser)} className="ac-fieldset"><div className="adm-form-grid">
            <Input label="RUT profesional" required value={proForm.rut} maxLength={20} placeholder="12.345.678-5" onChange={v => setProForm(f => ({...f, rut:v}))}/>
            <Input label="N.° de registro profesional" value={proForm.registration_number} maxLength={80} onChange={v => setProForm(f => ({...f, registration_number:v}))}/>
            <Input label="Profesión" required value={proForm.profession} onChange={v => setProForm(f => ({...f, profession:v}))}/>
          </div><div className="adm-form-section"><h4>Especialidades</h4><p>Seleccione las que correspondan a este profesional.</p>
            <div className="adm-check-grid">{specialties.filter(s => s.is_active || proForm.specialties.includes(s.id)).map(s => <label className="adm-check" key={s.id}><input type="checkbox" checked={proForm.specialties.includes(s.id)} onChange={() => toggleSpecialty(s.id)}/><span>{s.name}</span></label>)}</div>
          </div>{proRecord?.professional_id && <label className="adm-switch"><input type="checkbox" checked={proActive} onChange={e => setProActive(e.target.checked)}/> Perfil profesional activo</label>}</fieldset>
          <div className="adm-form-section"><h4>Habilitación por sucursales</h4>
            <p>La membresía del usuario determina dónde puede trabajar. Al cambiarla también pueden cambiar otros accesos asociados a esa membresía.</p>
            <label className="adm-switch"><input type="checkbox" checked={proForm.all_branches_access} onChange={e => setProForm(f => ({...f, all_branches_access:e.target.checked}))}/> Todas las sucursales de la clínica</label>
            {!proForm.all_branches_access && <div className="adm-check-grid">{branches.filter(b => b.is_active || proForm.branches.includes(b.id)).map(b => <label className="adm-check" key={b.id}><input type="checkbox" checked={proForm.branches.includes(b.id)} onChange={() => toggleBranch(b.id)}/><span>{b.name}</span></label>)}</div>}
          </div>
          <ProfessionalAgendaEditor professionalId={proRecord?.professional_id} branches={branches}
            allowedBranches={proForm.all_branches_access ? branches.map(b=>b.id) : proForm.branches}
            draft={agendaDraft} onDraftChange={setAgendaDraft} disabled={saving}/>
        </>}
        {editor === 'specialty'  && <div className="adm-form-grid"><Input label="Código" required disabled={Boolean(specialtyForm.id)} value={specialtyForm.code} onChange={v => setSpecialtyForm(f => ({...f,code:v}))} maxLength={32}/>
          <Input label="Nombre" required value={specialtyForm.name} onChange={v => setSpecialtyForm(f => ({...f,name:v}))}/>
          <Input label="Descripción" value={specialtyForm.description} maxLength={300} onChange={v => setSpecialtyForm(f => ({...f,description:v}))}/>
          {specialtyForm.id && <label className="adm-switch"><input type="checkbox" checked={specialtyForm.is_active} onChange={e => setSpecialtyForm(f => ({...f,is_active:e.target.checked}))}/> Especialidad activa</label>}</div>}
        {editor === 'service' && <><div className="adm-form-grid"><Input label="Código único" required disabled={Boolean(serviceRecord)} value={serviceForm.code} maxLength={32} onChange={v => setServiceForm(f => ({...f,code:v}))}/>
          <Input label="Nombre de prestación" required value={serviceForm.name} onChange={v => setServiceForm(f => ({...f,name:v}))}/>
          <Input label="Categoría" value={serviceForm.category} maxLength={80} onChange={v => setServiceForm(f => ({...f,category:v}))}/>
          <Input label="Descripción" value={serviceForm.description} maxLength={500} onChange={v => setServiceForm(f => ({...f,description:v}))}/>
          <label className="field"><span>Duración estimada (minutos)</span><input type="number" min="5" max="480" required value={serviceForm.default_duration_minutes}
            onChange={e => setServiceForm(f => ({...f,default_duration_minutes:Number(e.target.value)}))}/></label></div>
          {serviceRecord && <label className="adm-switch"><input type="checkbox" checked={serviceActive} onChange={e => setServiceActive(e.target.checked)}/> Prestación activa</label>}</>}
        {editor === 'tariff' && <><div className="adm-form-grid">
          <label className="field"><span>Prestación</span><select required disabled={Boolean(tariffRecord)} value={tariffForm.service} onChange={e => setTariffForm(f => ({...f,service:e.target.value}))}>
            <option value="">Seleccione</option>{services.filter(s => s.is_active || s.id === tariffForm.service).map(s => <option key={s.id} value={s.id}>{s.code} · {s.name}</option>)}</select></label>
          <label className="field"><span>Sucursal</span><select required disabled={Boolean(tariffRecord)} value={tariffForm.branch} onChange={e => setTariffForm(f => ({...f,branch:e.target.value}))}>
            <option value="">Seleccione</option>{branches.filter(b => b.is_active || b.id === tariffForm.branch).map(b => <option key={b.id} value={b.id}>{b.name}</option>)}</select></label>
          <label className="field"><span>Precio (CLP)</span><input inputMode="numeric" required={!tariffRecord} disabled={Boolean(tariffRecord)}
            value={priceInput} placeholder="0" onFocus={e => e.currentTarget.select()} onChange={e => setPriceInput(e.target.value.replace(/[^\d.\s$]/g,''))}/></label>
          <label className="field"><span>Vigente desde</span><input type="date" required disabled={Boolean(tariffRecord)} value={tariffForm.valid_from}
            onChange={e => setTariffForm(f => ({...f,valid_from:e.target.value}))}/></label>
          <label className="field"><span>Vigente hasta (opcional)</span><input type="date" value={tariffForm.valid_until || ''}
            min={tariffRecord ? undefined : tariffForm.valid_from}
            onChange={e => setTariffForm(f => ({...f,valid_until:e.target.value || null}))}/></label>
        </div>{!tariffRecord ? <label className="adm-switch"><input type="checkbox" checked={tariffForm.replace_previous}
          onChange={e => setTariffForm(f => ({...f,replace_previous:e.target.checked}))}/> Terminar automáticamente el arancel anterior cuando comienza el nuevo</label>
        : <label className="adm-switch"><input type="checkbox" checked={tariffActive} onChange={e => setTariffActive(e.target.checked)}/> Arancel activo</label>}
        <div className="ac-hint"><CalendarRange size={16}/>{tariffRecord ? `Precio histórico: ${currency(tariffRecord.price_clp)}. Para cambiarlo, crea otro arancel.`
          : 'Montos enteros en CLP. No se calculan impuestos ni se actualizan presupuestos emitidos.'}</div></>}
        {error && <div className="form-error" role="alert"><AlertCircle size={16}/>{error}</div>}
        <div className="adm-form-actions"><button className="btn btn-secondary" type="button" disabled={saving} onClick={() => setEditor(null)}>Cancelar</button>
          <button className="btn btn-primary" disabled={saving} type="submit">{saving ? <LoaderCircle size={16} className="spin"/> : <CheckCircle2 size={16}/>} Guardar</button></div>
      </form>
    </Modal>}
  </div>
}

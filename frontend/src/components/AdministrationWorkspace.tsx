import { useCallback, useEffect, useMemo, useState, type FormEvent } from 'react'
import {
  Activity, AlertCircle, ArrowRight, BadgeCheck, Building2, Check, ChevronDown,
  ClipboardList, FileClock, KeyRound, LoaderCircle, MapPin, Plus, RefreshCcw,
  Save, Search, Settings2, Shield, ShieldCheck, SlidersHorizontal, UserRound,
  UserRoundPlus, UsersRound, X,
} from 'lucide-react'
import * as api from '../lib/api'
import type { AdminBranch, AdminEvent, AdminOrganization, AdminOverview, AdminUser,
  AdminNewUser, AdminUserUpdate } from '../types'
import Modal from './Modal'
import AdminCatalogWorkspace, { type CatalogTab } from './AdminCatalogWorkspace'
import ChairManagementWorkspace from './ChairManagementWorkspace'

type Tab = 'users' | 'branches' | 'organizations' | 'audit' | 'chairs' | CatalogTab
type Editor = 'new-user' | 'edit-user' | 'new-branch' | 'edit-branch' | 'new-org' | 'edit-org' | null
const tabs: { id: Tab; label: string; icon: typeof UsersRound }[] = [
  { id: 'users', label: 'Usuarios y permisos', icon: UsersRound },
  { id: 'branches', label: 'Sucursales', icon: MapPin },
  { id: 'organizations', label: 'Clínicas', icon: Building2 },
  { id: 'professionals', label: 'Profesionales', icon: UserRound },
  { id: 'chairs', label: 'Sillones dentales', icon: MapPin },
  { id: 'specialties', label: 'Especialidades', icon: BadgeCheck },
  { id: 'services', label: 'Prestaciones', icon: ClipboardList },
  { id: 'tariffs', label: 'Aranceles', icon: SlidersHorizontal },
  { id: 'audit', label: 'Bitácora', icon: FileClock },
]
const emptyUser = (): AdminNewUser => ({
  organization: '', username: '', first_name: '', last_name: '', email: '', password: '',
  roles: ['RECEPTION'], branches: [], all_branches_access: false,
})
const emptyBranch = (): AdminBranch => ({ id: '', organization: '', name: '', code: '',
  address: '', commune: '', region: '', is_active: true })
const emptyOrg = (): AdminOrganization => ({ id: '', name: '', legal_name: '', tax_id: '',
  email: '', phone: '', is_active: true })

function initials(name: string) {
  return name.trim().split(/\s+/).slice(0, 2).map(s => s[0]).join('').toUpperCase() || 'US'
}
function localDate(value: string) {
  const d = new Date(value)
  return Number.isFinite(d.getTime()) ? new Intl.DateTimeFormat('es-CL', {
    day: '2-digit', month: 'short', year: 'numeric', hour: '2-digit', minute: '2-digit',
    timeZone: 'America/Santiago',
  }).format(d) : '—'
}
function Field({ title, value, onChange, type = 'text', required = false, placeholder = '', disabled = false }: {
  title: string; value: string; onChange: (value: string) => void;
  type?: string; required?: boolean; placeholder?: string; disabled?: boolean
}) {
  return <label className="field"><span>{title}</span><input required={required} disabled={disabled} type={type} value={value}
    onChange={e => onChange(e.target.value)} placeholder={placeholder} autoComplete={type === 'password' ? 'new-password' : 'off'} /></label>
}

export default function AdministrationWorkspace({ organizationId, isSuperuser, onReloadClinics }: {
  organizationId: string; isSuperuser: boolean; onReloadClinics: () => Promise<void>
}) {
  const [tab, setTab] = useState<Tab>('users')
  const [overview, setOverview] = useState<AdminOverview | null>(null)
  const [activeOrg, setActiveOrg] = useState(organizationId)
  const [users, setUsers] = useState<AdminUser[]>([])
  const [events, setEvents] = useState<AdminEvent[]>([])
  const [loading, setLoading] = useState(true)
  const [saving, setSaving] = useState(false)
  const [error, setError] = useState('')
  const [success, setSuccess] = useState('')
  const [search, setSearch] = useState('')
  const [editor, setEditor] = useState<Editor>(null)
  const [userForm, setUserForm] = useState<AdminNewUser>(emptyUser)
  const [editingUser, setEditingUser] = useState<AdminUser | null>(null)
  const [membershipActive, setMembershipActive] = useState(true)
  const [userActive, setUserActive] = useState(true)
  const [branchForm, setBranchForm] = useState<AdminBranch>(emptyBranch)
  const [orgForm, setOrgForm] = useState<AdminOrganization>(emptyOrg)

  const refresh = useCallback(async (orgId: string) => {
    setLoading(true); setError('')
    try {
      const data = await api.adminOverview(orgId)
      setOverview(data); setActiveOrg(data.organization.id)
      const [u, e] = await Promise.all([api.adminUsers(data.organization.id), api.adminEvents(data.organization.id)])
      setUsers(u); setEvents(e)
    } catch (err) {
      setError(err instanceof Error ? err.message : 'No se pudo abrir Administración.')
    } finally { setLoading(false) }
  }, [])

  useEffect(() => { void refresh(organizationId) }, [organizationId, refresh])
  const orgId = overview?.organization.id || activeOrg
  const branches = overview?.branches || []
  const filtered = useMemo(() => users.filter(user => {
    const q = search.toLocaleLowerCase('es-CL').trim()
    return `${user.username} ${user.first_name} ${user.last_name} ${user.email} ${user.roles.join(' ')}`
      .toLocaleLowerCase('es-CL').includes(q)
  }), [users, search])

  const close = () => { if (!saving) setEditor(null) }
  const roleName = (code: string) => overview?.roles.find(r => r.code === code)?.name ||
    ({ ADMIN: 'Administración', RECEPTION: 'Recepción', DENTIST: 'Odontólogo' }[code] || code)

  function startNewUser() {
    const data = emptyUser()
    data.organization = orgId
    data.branches = branches.filter(b => b.is_active).slice(0, 1).map(b => b.id)
    if (!overview?.roles.some(r => r.code === 'RECEPTION')) data.roles = overview?.roles.slice(0, 1).map(r => r.code) || []
    setUserForm(data); setEditingUser(null); setUserActive(true); setMembershipActive(true); setEditor('new-user')
  }
  function editUser(user: AdminUser) {
    setEditingUser(user)
    setUserForm({ organization: orgId, username: user.username, email: user.email,
      password: '', first_name: user.first_name, last_name: user.last_name,
      roles: [...user.roles], branches: [...user.branches], all_branches_access: user.all_branches_access })
    setUserActive(user.is_active); setMembershipActive(user.membership_active); setEditor('edit-user')
  }
  function editBranch(branch?: AdminBranch) {
    setBranchForm(branch ? { ...branch } : { ...emptyBranch(), organization: orgId })
    setEditor(branch ? 'edit-branch' : 'new-branch')
  }
  function editOrg(org?: AdminOrganization) {
    setOrgForm(org ? { ...org } : emptyOrg())
    setEditor(org ? 'edit-org' : 'new-org')
  }

  async function submit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault()
    if (!editor || saving || !overview) return
    setError(''); setSuccess(''); setSaving(true)
    try {
      if (editor === 'new-user') {
        await api.adminCreateUser(userForm)
      } else if (editor === 'edit-user' && editingUser) {
        const update: AdminUserUpdate = {
          first_name: userForm.first_name, last_name: userForm.last_name,
          email: userForm.email, roles: userForm.roles,
          all_branches_access: userForm.all_branches_access, branches: userForm.branches,
          membership_active: membershipActive, is_active: userActive,
        }
        await api.adminUpdateUser(editingUser.id, orgId, update)
      } else if (editor === 'new-branch') {
        await api.adminCreateBranch({ organization: orgId, name: branchForm.name,
          code: branchForm.code, address: branchForm.address,
          commune: branchForm.commune, region: branchForm.region })
      } else if (editor === 'edit-branch') {
        await api.adminUpdateBranch(branchForm.id, { name: branchForm.name, code: branchForm.code,
          address: branchForm.address, commune: branchForm.commune,
          region: branchForm.region, is_active: branchForm.is_active })
      } else if (editor === 'new-org') {
        const created = await api.adminCreateOrganization({ name: orgForm.name, tax_id: orgForm.tax_id,
          legal_name: orgForm.legal_name, email: orgForm.email, phone: orgForm.phone })
        await onReloadClinics()
        setEditor(null)
        await refresh(created.id)
        setSuccess('Clínica creada. Ahora puedes agregar sus sucursales y usuarios.')
        return
      } else if (editor === 'edit-org') {
        const data = isSuperuser ? { ...orgForm } : {
          legal_name: orgForm.legal_name, email: orgForm.email, phone: orgForm.phone,
        }
        if ('id' in data) delete (data as Partial<AdminOrganization>).id
        await api.adminUpdateOrganization(orgForm.id, data)
      }
      setEditor(null)
      await refresh(orgId)
      if (editor === 'new-branch' || editor === 'edit-branch' || editor === 'edit-org') await onReloadClinics()
      setSuccess('Cambios guardados correctamente. La operación quedó registrada.')
    } catch (err) {
      setError(err instanceof Error ? err.message : 'No se pudieron guardar los cambios.')
    } finally { setSaving(false) }
  }

  if (loading && !overview) return <div className="adm-loading"><LoaderCircle size={22} className="spin"/> Conectando con la administración…</div>
  if (!overview) return <div className="surface adm-error"><AlertCircle size={22}/>{error || 'Administración no disponible.'}<button type="button" className="btn btn-secondary" onClick={() => void refresh(organizationId)}>Reintentar</button></div>

  return <div className="adm-workspace">
    <section className="adm-hero">
      <div className="adm-hero-copy"><div className="adm-kicker"><ShieldCheck size={16}/> CENTRO DE CONTROL</div>
        <h2>Administración de tu clínica</h2>
        <p>Tu equipo, sucursales y accesos, organizados en un solo lugar.</p>
      </div>
      <div className="adm-hero-icon"><Settings2 size={39} strokeWidth={1.35}/></div>
    </section>

    <section className="adm-toolbar surface">
      <div className="adm-selector"><Building2 size={18}/><div><small>CLÍNICA ADMINISTRADA</small>
        <select aria-label="Clínica para administrar" value={orgId} onChange={e => void refresh(e.target.value)}>
          {overview.organizations.map(org => <option key={org.id} value={org.id}>{org.name}</option>)}
        </select></div><ChevronDown size={17}/>
      </div>
      <button type="button" className="btn btn-secondary" onClick={() => void refresh(orgId)} disabled={loading}><RefreshCcw size={16} className={loading ? 'spin' : ''}/> Actualizar</button>
    </section>

    {success && <div className="adm-notice adm-success"><BadgeCheck size={18}/>{success}<button aria-label="Cerrar aviso" type="button" onClick={() => setSuccess('')}><X size={15}/></button></div>}
    {error && <div className="adm-notice adm-danger" role="alert"><AlertCircle size={18}/>{error}<button aria-label="Cerrar aviso" type="button" onClick={() => setError('')}><X size={15}/></button></div>}

    <div className="adm-stats">
      <div className="adm-stat"><div className="adm-stat-icon green"><UsersRound size={21}/></div><div><span>Colaboradores activos</span><strong>{overview.users_active}</strong><small>Acceso habilitado</small></div></div>
      <div className="adm-stat"><div className="adm-stat-icon blue"><MapPin size={21}/></div><div><span>Sucursales</span><strong>{branches.length}</strong><small>{branches.filter(b => b.is_active).length} operativas</small></div></div>
      <div className="adm-stat"><div className="adm-stat-icon purple"><Shield size={21}/></div><div><span>Perfiles asignados</span><strong>{overview.members_count}</strong><small>En esta clínica</small></div></div>
    </div>

    <div className="adm-section surface">
      <nav className="adm-tabs" aria-label="Secciones de administración">
        {tabs.map(({id,label,icon: Icon}) => <button className={tab === id ? 'adm-tab active' : 'adm-tab'} key={id} type="button" onClick={() => { setTab(id); setSearch(''); setError('') }}><Icon size={17}/>{label}</button>)}
      </nav>
      <div className="adm-content">
        <div className="adm-heading">
          <div><p className="adm-eyebrow">GESTIÓN CENTRALIZADA</p>
            <h3>{tabs.find(x => x.id === tab)?.label}</h3>
            <p>{tab === 'users' ? 'Cuentas y permisos independientes para cada clínica.' : tab === 'branches' ? 'Direcciones y centros de atención administrados.' : tab === 'organizations' ? 'Datos institucionales y configuración de la clínica.' : tab === 'professionals' ? 'Perfiles, especialidades y habilitación de sucursales.' : tab === 'chairs' ? 'Sillones opcionales y turnos por sucursal.' : tab === 'specialties' ? 'Catálogo global de especialidades odontológicas.' : tab === 'services' ? 'Prestaciones y códigos de servicio propios de tu clínica.' : tab === 'tariffs' ? 'Precios por sucursal y vigencias en pesos chilenos.' : 'Historial de acciones administrativas registradas.'}</p>
          </div>
          {tab === 'users' && <button className="btn btn-primary" type="button" onClick={startNewUser}><UserRoundPlus size={17}/> Nuevo usuario</button>}
          {tab === 'branches' && <button className="btn btn-primary" type="button" onClick={() => editBranch()}><Plus size={17}/> Nueva sucursal</button>}
          {tab === 'organizations' && isSuperuser && <button className="btn btn-primary" type="button" onClick={() => editOrg()}><Plus size={17}/> Nueva clínica</button>}
        </div>

        {tab === 'chairs' && <ChairManagementWorkspace key={orgId} organizationId={orgId} branches={branches}/>}
        {(['professionals','specialties','services','tariffs'] as Tab[]).includes(tab) && <AdminCatalogWorkspace key={`${orgId}:${tab}`} tab={tab as CatalogTab} organizationId={orgId} branches={branches} isSuperuser={isSuperuser} onChanged={() => void refresh(orgId)}/> }

        {tab === 'users' && <>
          <div className="adm-search"><Search size={17}/><input aria-label="Buscar usuario" placeholder="Buscar por nombre, usuario, correo o rol…" value={search} onChange={e => setSearch(e.target.value)}/><SlidersHorizontal size={16}/></div>
          <div className="adm-scroll"><table className="adm-table"><thead><tr><th>USUARIO</th><th>ROL</th><th>ACCESO A SUCURSALES</th><th>ESTADO</th><th></th></tr></thead><tbody>
            {filtered.map(user => <tr key={user.membership_id}><td><div className="adm-person"><span className="adm-avatar">{initials(`${user.first_name || user.username} ${user.last_name}`)}</span><div><strong>{`${user.first_name} ${user.last_name}`.trim() || user.username}</strong><small>{user.username} · {user.email}</small></div></div></td><td><div className="adm-tags">{user.roles.map(role => <span className="adm-role" key={role}>{roleName(role)}</span>)}</div></td><td><span className="adm-muted">{user.all_branches_access ? 'Todas las sucursales' : user.branches.map(id => branches.find(b => b.id === id)?.name || 'Sucursal').join(', ') || 'Sin asignar'}</span></td><td><span className={`adm-status ${user.is_active && user.membership_active ? 'ok' : 'off'}`}><span/>{user.is_active && user.membership_active ? 'Activo' : 'Inactivo'}</span></td><td><button type="button" className="adm-row-action" onClick={() => editUser(user)}>Editar <ArrowRight size={15}/></button></td></tr>)}
            {!filtered.length && <tr><td colSpan={5} className="adm-empty">No se encontraron usuarios para esta búsqueda.</td></tr>}
          </tbody></table></div>
          <div className="adm-footer"><ShieldCheck size={15}/> Los cambios de permisos se validan en el servidor y quedan registrados. <span>{filtered.length} usuarios</span></div>
        </>}

        {tab === 'branches' && <div className="adm-cards">{branches.map(branch => <div key={branch.id} className="adm-location-card"><div className="adm-card-top"><span className="adm-location-icon"><MapPin size={22}/></span><span className={`adm-status ${branch.is_active ? 'ok' : 'off'}`}><span/>{branch.is_active ? 'Activa' : 'Inactiva'}</span></div><h4>{branch.name}</h4><p>{[branch.address, branch.commune, branch.region].filter(Boolean).join(' · ') || 'Sin dirección registrada'}</p><div className="adm-card-bottom"><span>Código: {branch.code}</span><button type="button" onClick={() => editBranch(branch)}>Configurar <ArrowRight size={15}/></button></div></div>)}
          {!branches.length && <p className="adm-empty">Esta clínica todavía no tiene sucursales. Crea la primera para comenzar.</p>}
        </div>}

        {tab === 'organizations' && <div className="adm-org-card"><div className="adm-org-mark"><Building2 size={27}/></div><div className="adm-org-info"><div className="adm-org-title"><h4>{overview.organization.name}</h4><span className={`adm-status ${overview.organization.is_active ? 'ok' : 'off'}`}><span/>{overview.organization.is_active ? 'Operativa' : 'Inactiva'}</span></div><p>{overview.organization.legal_name || 'Sin razón social registrada'}</p><div className="adm-org-metadata"><span>Identificación: {overview.organization.tax_id}</span><span>Correo: {overview.organization.email || 'Sin registrar'}</span><span>Teléfono: {overview.organization.phone || 'Sin registrar'}</span></div></div><button type="button" className="btn btn-secondary" onClick={() => editOrg(overview.organization)}>Editar datos <ArrowRight size={16}/></button></div>}

        {tab === 'audit' && <div className="adm-audit"><div className="adm-audit-caption"><ClipboardList size={17}/> Últimas {events.length} acciones administrativas</div>{events.map(event => <div className="adm-audit-item" key={event.id}><div className="adm-audit-dot"><Activity size={16}/></div><div><strong>{event.summary}</strong><p>{event.actor} · {event.target_type} · {event.action}</p></div><time>{localDate(event.created_at)}</time></div>)}{!events.length && <p className="adm-empty">Todavía no hay cambios administrativos registrados.</p>}</div>}
      </div>
    </div>

    {editor && <Modal title={editor === 'new-user' ? 'Crear colaborador' : editor === 'edit-user' ? 'Editar colaborador' : editor === 'new-branch' ? 'Nueva sucursal' : editor === 'edit-branch' ? 'Editar sucursal' : editor === 'new-org' ? 'Nueva clínica' : 'Datos de la clínica'} eyebrow="ADMINISTRACIÓN · DIS" onClose={close} wide>
      <form className="adm-form" onSubmit={e => void submit(e)}>
        {(editor === 'new-user' || editor === 'edit-user') && <>
          <div className="adm-form-grid">
            {editor === 'new-user' && <Field title="Nombre de usuario" required value={userForm.username} onChange={v => setUserForm(f => ({ ...f, username: v }))} placeholder="ej. recepcion_central"/>}
            <Field title="Correo electrónico" type="email" required value={userForm.email} onChange={v => setUserForm(f => ({ ...f, email: v }))}/>
            <Field title="Nombres" value={userForm.first_name} onChange={v => setUserForm(f => ({ ...f, first_name: v }))}/>
            <Field title="Apellidos" value={userForm.last_name} onChange={v => setUserForm(f => ({ ...f, last_name: v }))}/>
            {editor === 'new-user' && <Field title="Contraseña inicial" type="password" required value={userForm.password} onChange={v => setUserForm(f => ({ ...f, password: v }))} placeholder="Contraseña segura"/>}
          </div>
          <div className="adm-form-section"><h4><KeyRound size={17}/> Rol de acceso</h4><p>El rol define qué puede hacer el usuario dentro del sistema.</p><div className="adm-check-grid">{overview.roles.map(role => <label className="adm-check" key={role.code}><input type="checkbox" checked={userForm.roles.includes(role.code)} onChange={e => setUserForm(f => ({ ...f, roles: e.target.checked ? [...f.roles, role.code] : f.roles.filter(x => x !== role.code) }))}/><span>{role.name}</span>{userForm.roles.includes(role.code) && <Check size={15}/>}</label>)}</div></div>
          <div className="adm-form-section"><h4><MapPin size={17}/> Sucursales autorizadas</h4><label className="adm-switch"><input type="checkbox" checked={userForm.all_branches_access} onChange={e => setUserForm(f => ({ ...f, all_branches_access: e.target.checked }))}/><span>Acceso a todas las sucursales de esta clínica</span></label>
            {!userForm.all_branches_access && <div className="adm-check-grid">{branches.filter(b => b.is_active).map(branch => <label className="adm-check" key={branch.id}><input type="checkbox" checked={userForm.branches.includes(branch.id)} onChange={e => setUserForm(f => ({ ...f, branches: e.target.checked ? [...f.branches, branch.id] : f.branches.filter(x => x !== branch.id) }))}/><span>{branch.name}</span>{userForm.branches.includes(branch.id) && <Check size={15}/>}</label>)}</div>}
          </div>
          {editor === 'edit-user' && <div className="adm-form-section"><h4>Estado de la cuenta</h4><label className="adm-switch"><input type="checkbox" checked={userActive} onChange={e => setUserActive(e.target.checked)}/> Usuario activo</label><label className="adm-switch"><input type="checkbox" checked={membershipActive} onChange={e => setMembershipActive(e.target.checked)}/> Membresía activa en esta clínica</label></div>}
          <p className="adm-form-hint"><ShieldCheck size={15}/> Un usuario con rol odontólogo necesita además un perfil profesional y asignación clínica para atender pacientes.</p>
        </>}
        {(editor === 'new-branch' || editor === 'edit-branch') && <div className="adm-form-grid"><Field title="Nombre de sucursal" required value={branchForm.name} onChange={v => setBranchForm(f => ({...f,name:v}))}/><Field title="Código" required value={branchForm.code} onChange={v => setBranchForm(f => ({...f,code:v}))}/><Field title="Dirección" value={branchForm.address} onChange={v => setBranchForm(f => ({...f,address:v}))}/><Field title="Comuna" value={branchForm.commune} onChange={v => setBranchForm(f => ({...f,commune:v}))}/><Field title="Región" value={branchForm.region} onChange={v => setBranchForm(f => ({...f,region:v}))}/>{editor === 'edit-branch' && <label className="adm-switch"><input type="checkbox" checked={branchForm.is_active} onChange={e => setBranchForm(f => ({...f,is_active:e.target.checked}))}/> Sucursal activa</label>}</div>}
        {(editor === 'new-org' || editor === 'edit-org') && <div className="adm-form-grid"><Field title="Nombre comercial" disabled={editor === 'edit-org' && !isSuperuser} required value={orgForm.name} onChange={v => setOrgForm(f => ({...f,name:v}))}/><Field title="Razón social" value={orgForm.legal_name} onChange={v => setOrgForm(f => ({...f,legal_name:v}))}/><Field title="Identificación tributaria" disabled={editor === 'edit-org' && !isSuperuser} required value={orgForm.tax_id} onChange={v => setOrgForm(f => ({...f,tax_id:v}))}/><Field title="Correo institucional" type="email" value={orgForm.email} onChange={v => setOrgForm(f => ({...f,email:v}))}/><Field title="Teléfono" value={orgForm.phone} onChange={v => setOrgForm(f => ({...f,phone:v}))}/>{editor === 'edit-org' && isSuperuser && <label className="adm-switch"><input type="checkbox" checked={orgForm.is_active} onChange={e => setOrgForm(f => ({...f,is_active:e.target.checked}))}/> Clínica activa</label>}</div>}
        {error && <div className="form-error" role="alert"><AlertCircle size={17}/>{error}</div>}
        <div className="adm-form-actions"><button type="button" className="btn btn-secondary" disabled={saving} onClick={close}>Cancelar</button><button className="btn btn-primary" disabled={saving} type="submit">{saving ? <LoaderCircle size={17} className="spin"/> : <Save size={17}/>} Guardar cambios</button></div>
      </form>
    </Modal>}
  </div>
}

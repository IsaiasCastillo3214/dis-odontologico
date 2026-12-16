"""Administración 1.0: usuarios y ámbitos, clínicas, sucursales y auditoría.

Permisos comprobados por organización en todas las operaciones; nunca se confía
solo en los controles visibles del frontend. Sin API para privilegios globales.
"""
from uuid import UUID

from django.contrib.auth import get_user_model
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import IntegrityError, transaction
from django.db.models import Q
from rest_framework import status
from rest_framework.exceptions import NotFound, PermissionDenied, ValidationError
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.models import Membership, MembershipBranch, MembershipRole, Role
from apps.accounts.services import get_user_active_memberships
from apps.organizations.models import Branch, Organization
from apps.bookings.models import Appointment
from django.utils import timezone
from .models import AdministrationEvent

User = get_user_model()


def _uuid(value, field='organization'):
    try:
        return UUID(str(value))
    except (TypeError, ValueError, AttributeError) as exc:
        raise ValidationError({field: 'Indique un identificador válido.'}) from exc


def _required_text(value, field, limit=160):
    if not isinstance(value, str) or not value.strip() or len(value.strip()) > limit:
        raise ValidationError({field: f'Campo obligatorio (máximo {limit} caracteres).'})
    return value.strip()


def _optional_text(value, field, limit=240):
    if not isinstance(value, str) or len(value.strip()) > limit:
        raise ValidationError({field: f'Texto inválido (máximo {limit} caracteres).'})
    return value.strip()


def _boolean(value, field):
    if type(value) is not bool:
        raise ValidationError({field: 'Seleccione verdadero o falso.'})
    return value


def _keys(data, allowed):
    if not isinstance(data, dict):
        raise ValidationError({'detail': 'Se requiere un objeto JSON.'})
    extra = set(data.keys()) - set(allowed)
    if extra:
        raise ValidationError({'detail': 'Campos no permitidos: ' + ', '.join(sorted(extra))})


def _full_clean(instance):
    try:
        instance.full_clean()
    except DjangoValidationError as exc:
        raise ValidationError(getattr(exc, 'message_dict', {'detail': exc.messages})) from exc


def _active_admin(user, organization):
    if not user or not user.is_authenticated or not user.is_active:
        return False
    if user.is_superuser:
        return True
    if not organization.is_active:
        return False
    return get_user_active_memberships(user).filter(
        organization=organization, roles__code='ADMIN', roles__is_active=True,
    ).distinct().exists()


def _organizations(user):
    if user.is_superuser:
        return Organization.objects.all().order_by('name')
    org_ids = get_user_active_memberships(user).filter(
        roles__code='ADMIN', roles__is_active=True,
        organization__is_active=True,
    ).values_list('organization_id', flat=True)
    return Organization.objects.filter(pk__in=org_ids).order_by('name')


def _organization(request, organization_id=None):
    raw_id = organization_id if organization_id is not None else request.query_params.get('organization')
    org = Organization.objects.filter(pk=_uuid(raw_id)).first()
    if org is None or not _active_admin(request.user, org):
        raise NotFound('Clínica no disponible para administración.')
    return org


def _branch(request, pk):
    branch = Branch.objects.select_related('organization').filter(pk=_uuid(pk, 'branch')).first()
    if branch is None or not _active_admin(request.user, branch.organization):
        raise NotFound('Sucursal no disponible.')
    return branch


def _audit(request, org, action, target_type, target, summary, details=None):
    AdministrationEvent.objects.create(
        organization=org, actor=request.user, action=action,
        target_type=target_type, target_id=str(target.pk), summary=summary,
        details=details or {},
    )


def _org_data(org):
    return {'id': str(org.pk), 'name': org.name, 'legal_name': org.legal_name or '',
            'tax_id': org.tax_id, 'email': org.email or '', 'phone': org.phone or '',
            'is_active': org.is_active}


def _branch_data(branch):
    return {'id': str(branch.pk), 'organization': str(branch.organization_id),
            'name': branch.name, 'code': branch.code, 'address': branch.address or '',
            'commune': branch.commune or '', 'region': branch.region or '',
            'is_active': branch.is_active}


def _active_role_codes(membership):
    return sorted(MembershipRole.objects.filter(membership=membership, role__is_active=True)
                  .values_list('role__code', flat=True))


def _user_data(membership):
    user = membership.user
    branch_ids = list(MembershipBranch.objects.filter(membership=membership)
                      .values_list('branch_id', flat=True))
    return {
        'id': str(user.pk), 'membership_id': str(membership.pk),
        'username': user.username, 'email': user.email or '',
        'first_name': user.first_name, 'last_name': user.last_name,
        'is_active': user.is_active, 'membership_active': membership.is_active,
        'roles': _active_role_codes(membership),
        'all_branches_access': membership.all_branches_access,
        'branches': [str(pk) for pk in branch_ids],
    }


def _allowed_roles(user):
    queryset = Role.objects.filter(is_active=True).order_by('name')
    if not user.is_superuser:
        queryset = queryset.filter(code__in=['RECEPTION', 'DENTIST'])
    return list(queryset.values('code', 'name'))


def _parse_branches(org, raw, all_access):
    if type(raw) is not list or len(raw) != len(set(str(x) for x in raw)):
        raise ValidationError({'branches': 'Seleccione sucursales sin duplicados.'})
    branch_ids = []
    for val in raw:
        branch_ids.append(_uuid(val, 'branches'))
    valid = set(Branch.objects.filter(organization=org, is_active=True, pk__in=branch_ids)
                .values_list('pk', flat=True))
    if len(valid) != len(branch_ids):
        raise ValidationError({'branches': 'Una o más sucursales no pertenecen a esta clínica o están inactivas.'})
    if not all_access and not valid:
        raise ValidationError({'branches': 'Asigne al menos una sucursal o habilite acceso a todas.'})
    return branch_ids


def _parse_roles(request, raw):
    if type(raw) is not list or not raw or not all(isinstance(x, str) for x in raw):
        raise ValidationError({'roles': 'Seleccione al menos un rol válido.'})
    allowed = {r['code'] for r in _allowed_roles(request.user)}
    values = set(raw)
    if values - allowed or len(values) != len(raw):
        raise ValidationError({'roles': 'Hay roles no autorizados o repetidos.'})
    roles = list(Role.objects.filter(is_active=True, code__in=values))
    if len(roles) != len(values):
        raise ValidationError({'roles': 'Uno de los roles no existe o está inactivo.'})
    return roles


def _set_membership(request, org, membership, roles, branch_ids, all_branches, active):
    membership.all_branches_access = all_branches
    membership.is_active = active
    membership.save(update_fields=['all_branches_access', 'is_active'])
    MembershipRole.objects.filter(membership=membership).delete()
    MembershipRole.objects.bulk_create([MembershipRole(membership=membership, role=role) for role in roles])
    MembershipBranch.objects.filter(membership=membership).delete()
    MembershipBranch.objects.bulk_create([MembershipBranch(membership=membership, branch_id=pk) for pk in branch_ids])


class AdminBase(APIView):
    permission_classes = [IsAuthenticated]
    def finalize_response(self, request, response, *args, **kwargs):
        response = super().finalize_response(request, response, *args, **kwargs)
        response['Cache-Control'] = 'private, no-store'
        response['Pragma'] = 'no-cache'
        return response


class AdministrationOverviewView(AdminBase):
    def get(self, request):
        orgs = list(_organizations(request.user))
        if not orgs:
            raise PermissionDenied('No tiene permisos de administración.')
        chosen = request.query_params.get('organization')
        if chosen:
            org = _organization(request)
        else:
            org = orgs[0]
        members = Membership.objects.filter(organization=org)
        return Response({
            'organization': _org_data(org),
            'organizations': [_org_data(o) for o in orgs],
            'branches': [_branch_data(b) for b in Branch.objects.filter(organization=org).order_by('name')],
            'roles': _allowed_roles(request.user),
            'members_count': members.count(),
            'users_active': members.filter(is_active=True, user__is_active=True).count(),
            'can_create_organization': bool(request.user.is_superuser),
            'can_assign_admin': bool(request.user.is_superuser),
        })


class AdministrationOrganizationsView(AdminBase):
    def get(self, request):
        return Response({'results': [_org_data(o) for o in _organizations(request.user)]})

    @transaction.atomic
    def post(self, request):
        if not request.user.is_superuser or not request.user.is_active:
            raise PermissionDenied('Solo el superadministrador puede crear clínicas.')
        _keys(request.data, {'name', 'legal_name', 'tax_id', 'email', 'phone'})
        org = Organization(
            name=_required_text(request.data.get('name'), 'name', 160),
            legal_name=_optional_text(request.data.get('legal_name', ''), 'legal_name'),
            tax_id=_required_text(request.data.get('tax_id'), 'tax_id', 40),
            email=_optional_text(request.data.get('email', ''), 'email'),
            phone=_optional_text(request.data.get('phone', ''), 'phone', 50),
        )
        _full_clean(org)
        org.save()
        _audit(request, org, 'CREATE', 'ORGANIZATION', org, 'Clínica creada', {'name': org.name})
        return Response(_org_data(org), status=status.HTTP_201_CREATED)


class AdministrationOrganizationDetailView(AdminBase):
    @transaction.atomic
    def patch(self, request, pk):
        org = _organization(request, pk)
        allowed = {'email', 'phone', 'legal_name'}
        if request.user.is_superuser:
            allowed |= {'name', 'tax_id', 'is_active'}
        _keys(request.data, allowed)
        before = _org_data(org)
        for field in allowed:
            if field not in request.data:
                continue
            raw = request.data[field]
            if field == 'is_active':
                # No se desactiva una clínica con reservas futuras vigentes.
                flag = _boolean(raw, field)
                if not flag and Appointment.objects.filter(
                    branch__organization=org, start_at__gte=timezone.now(),
                    status__in=['SCHEDULED', 'CONFIRMED', 'ARRIVED', 'WAITING', 'IN_PROGRESS'],
                ).exists():
                    raise ValidationError({'is_active': 'Existen reservas futuras activas.'})
                setattr(org, field, flag)
            else:
                setattr(org, field, (_required_text(raw, field, 160 if field == 'name' else 40) if field in ('name', 'tax_id') else _optional_text(raw, field, 240)))
        _full_clean(org)
        org.save()
        _audit(request, org, 'UPDATE', 'ORGANIZATION', org, 'Clínica actualizada',
               {'changed_fields': [x for x in allowed if before.get(x) != getattr(org, x)]})
        return Response(_org_data(org))


class AdministrationBranchesView(AdminBase):
    def get(self, request):
        org = _organization(request)
        return Response({'results': [_branch_data(b) for b in Branch.objects.filter(organization=org).order_by('name')]})

    @transaction.atomic
    def post(self, request):
        _keys(request.data, {'organization', 'name', 'code', 'address', 'commune', 'region'})
        org = _organization(request, request.data.get('organization'))
        branch = Branch(
            organization=org,
            name=_required_text(request.data.get('name'), 'name'),
            code=_required_text(request.data.get('code'), 'code', 32),
            address=_optional_text(request.data.get('address', ''), 'address'),
            commune=_optional_text(request.data.get('commune', ''), 'commune', 120),
            region=_optional_text(request.data.get('region', ''), 'region', 120),
        )
        _full_clean(branch)
        branch.save()
        # Quien administra y crea una sucursal debe poder verla en su ámbito operativo.
        # No se conceden accesos a otros usuarios ni roles adicionales.
        for member in get_user_active_memberships(request.user).filter(
            organization=org, roles__code='ADMIN', roles__is_active=True,
        ).distinct():
            if not member.all_branches_access:
                MembershipBranch.objects.get_or_create(membership=member, branch=branch)
        _audit(request, org, 'CREATE', 'BRANCH', branch, 'Sucursal creada', {'name': branch.name, 'code': branch.code})
        return Response(_branch_data(branch), status=status.HTTP_201_CREATED)


class AdministrationBranchDetailView(AdminBase):
    @transaction.atomic
    def patch(self, request, pk):
        branch = _branch(request, pk)
        _keys(request.data, {'name', 'code', 'address', 'commune', 'region', 'is_active'})
        before = _branch_data(branch)
        for field in ('name', 'code', 'address', 'commune', 'region', 'is_active'):
            if field in request.data:
                if field == 'is_active':
                    flag = _boolean(request.data[field], field)
                    if not flag and Appointment.objects.filter(
                        branch=branch, start_at__gte=timezone.now(),
                        status__in=['SCHEDULED', 'CONFIRMED', 'ARRIVED', 'WAITING', 'IN_PROGRESS'],
                    ).exists():
                        raise ValidationError({'is_active': 'Existen reservas futuras activas en esta sucursal.'})
                    branch.is_active = flag
                else:
                    value = ( _required_text(request.data[field], field, 32 if field == 'code' else 160)
                              if field in ('name', 'code')
                              else _optional_text(request.data[field], field, 240))
                    setattr(branch, field, value)
        _full_clean(branch)
        branch.save()
        _audit(request, branch.organization, 'UPDATE', 'BRANCH', branch, 'Sucursal actualizada',
               {'changed_fields': [x for x in before if before.get(x) != _branch_data(branch).get(x)]})
        return Response(_branch_data(branch))


class AdministrationUsersView(AdminBase):
    def get(self, request):
        org = _organization(request)
        memberships = Membership.objects.filter(organization=org).select_related('user').order_by('user__username')[:500]
        return Response({'results': [_user_data(m) for m in memberships]})

    @transaction.atomic
    def post(self, request):
        _keys(request.data, {'organization', 'username', 'email', 'first_name', 'last_name',
                             'password', 'roles', 'branches', 'all_branches_access'})
        org = _organization(request, request.data.get('organization'))
        username = _required_text(request.data.get('username'), 'username', 150)
        email = _required_text(request.data.get('email'), 'email', 254).lower()
        if User.objects.filter(Q(username__iexact=username) | Q(email__iexact=email)).exists():
            raise ValidationError({'username': 'Usuario o correo ya registrados.'})
        password = request.data.get('password')
        if not isinstance(password, str):
            raise ValidationError({'password': 'Indique una contraseña válida.'})
        roles = _parse_roles(request, request.data.get('roles'))
        all_access = _boolean(request.data.get('all_branches_access', False), 'all_branches_access')
        branch_ids = _parse_branches(org, request.data.get('branches', []), all_access)
        user = User(username=username, email=email,
                    first_name=_optional_text(request.data.get('first_name', ''), 'first_name', 150),
                    last_name=_optional_text(request.data.get('last_name', ''), 'last_name', 150),
                    is_active=True, is_staff=False, is_superuser=False)
        try:
            validate_password(password, user=user)
        except DjangoValidationError as exc:
            raise ValidationError({'password': exc.messages}) from exc
        user.set_password(password)
        _full_clean(user)
        user.save()
        m = Membership.objects.create(user=user, organization=org, all_branches_access=all_access)
        _set_membership(request, org, m, roles, branch_ids, all_access, True)
        _audit(request, org, 'CREATE', 'USER', user, 'Usuario creado',
               {'username': user.username, 'roles': [r.code for r in roles]})
        return Response(_user_data(m), status=status.HTTP_201_CREATED)


class AdministrationUserDetailView(AdminBase):
    @transaction.atomic
    def patch(self, request, pk):
        org = _organization(request)
        membership = (Membership.objects.select_for_update().select_related('user')
                      .filter(organization=org, user_id=_uuid(pk, 'user')).first())
        if membership is None:
            raise NotFound('Usuario no disponible en esta clínica.')
        user = membership.user
        _keys(request.data, {'first_name', 'last_name', 'email', 'roles', 'branches',
                             'all_branches_access', 'membership_active', 'is_active'})
        if user.is_superuser:
            raise PermissionDenied('No se gestionan cuentas superadministradoras desde este panel.')
        if not request.user.is_superuser and 'ADMIN' in _active_role_codes(membership):
            raise PermissionDenied('Solo el superadministrador puede modificar administradores.')
        if user.pk == request.user.pk:
            raise PermissionDenied('No puede modificar su propia cuenta o sus permisos aquí.')
        before = _user_data(membership)
        identity_keys = {'first_name', 'last_name', 'email', 'is_active'}
        if identity_keys.intersection(request.data) and Membership.objects.filter(user=user).exclude(pk=membership.pk).exists():
            raise ValidationError({'detail': 'Esta cuenta pertenece a varias clínicas. Edite solamente su membresía.'})
        for field in ('first_name', 'last_name', 'email'):
            if field in request.data:
                value = (_required_text(request.data[field], field, 254).lower() if field == 'email'
                         else _optional_text(request.data[field], field, 150))
                if field == 'email' and User.objects.filter(email__iexact=value).exclude(pk=user.pk).exists():
                    raise ValidationError({'email': 'El correo ya está registrado.'})
                setattr(user, field, value)
        if 'is_active' in request.data:
            user.is_active = _boolean(request.data['is_active'], 'is_active')
        _full_clean(user)
        user.save()
        all_access = _boolean(request.data.get('all_branches_access', membership.all_branches_access), 'all_branches_access')
        raw_branches = request.data.get('branches', before['branches'])
        branch_ids = _parse_branches(org, raw_branches, all_access)
        roles = (_parse_roles(request, request.data['roles']) if 'roles' in request.data else
                 [row.role for row in MembershipRole.objects.filter(membership=membership, role__is_active=True).select_related('role')])
        active = _boolean(request.data.get('membership_active', membership.is_active), 'membership_active')
        _set_membership(request, org, membership, roles, branch_ids, all_access, active)
        after = _user_data(membership)
        _audit(request, org, 'UPDATE', 'USER', user, 'Usuario actualizado',
               {'changed_fields': [field for field in after if before.get(field) != after.get(field)],
                'roles': after['roles']})
        return Response(after)


class AdministrationEventsView(AdminBase):
    def get(self, request):
        org = _organization(request)
        events = (AdministrationEvent.objects.filter(organization=org)
                  .select_related('actor').order_by('-created_at')[:200])
        return Response({'results': [
            {'id': str(e.pk), 'action': e.action, 'target_type': e.target_type,
             'target_id': e.target_id, 'summary': e.summary, 'actor': e.actor.username,
             'details': e.details, 'created_at': e.created_at.isoformat()}
            for e in events
        ]})

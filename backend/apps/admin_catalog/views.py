"""Administración 1.1: profesionales existentes, especialidades globales y aranceles locales.

Cada consulta a un recurso de clínica tiene scope de organización en servidor.
No expone privilegios de superusuario ni modifica presupuestos emitidos.
"""
from datetime import date, timedelta
from uuid import UUID

from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import IntegrityError, transaction
from django.utils import timezone
from rest_framework import status
from rest_framework.exceptions import NotFound, PermissionDenied, ValidationError
from rest_framework.response import Response

from apps.accounts.models import Membership, MembershipBranch
from apps.bookings.models import Appointment
from apps.organizations.models import Branch
from apps.professionals.models import Professional, Specialty
from apps.administration.views import AdminBase, _organization, _audit
from .models import CatalogService, CatalogTariff

ACTIVE_BOOKINGS = ['SCHEDULED', 'CONFIRMED', 'ARRIVED', 'WAITING', 'IN_PROGRESS']


def _uid(value, field):
    try:
        return UUID(str(value))
    except (ValueError, TypeError, AttributeError) as exc:
        raise ValidationError({field: 'Identificador inválido.'}) from exc


def _text(value, field, limit=160, required=False):
    if not isinstance(value, str) or len(value.strip()) > limit or (required and not value.strip()):
        raise ValidationError({field: f'Texto inválido (máximo {limit} caracteres).'} )
    return value.strip()


def _boolean(value, field):
    if type(value) is not bool:
        raise ValidationError({field: 'Utilice verdadero o falso.'})
    return value


def _positive(value, field, lo=0, hi=2_000_000_000):
    if type(value) is not int or value < lo or value > hi:
        raise ValidationError({field: f'Debe ser un entero entre {lo} y {hi}.'})
    return value


def _date(value, field, blank=False):
    if blank and value in (None, ''):
        return None
    if not isinstance(value, str):
        raise ValidationError({field: 'Use AAAA-MM-DD.'})
    try:
        parsed = date.fromisoformat(value)
    except ValueError as exc:
        raise ValidationError({field: 'Use AAAA-MM-DD.'}) from exc
    if parsed.isoformat() != value:
        raise ValidationError({field: 'Use AAAA-MM-DD.'})
    return parsed


def _allowed(data, allowed):
    if not isinstance(data, dict):
        raise ValidationError({'detail': 'Se requiere un objeto JSON.'})
    extras = set(data) - allowed
    if extras:
        raise ValidationError({'detail': 'Campos no permitidos: ' + ', '.join(sorted(extras))})


def _clean(instance):
    try:
        instance.full_clean()
    except DjangoValidationError as exc:
        raise ValidationError(getattr(exc, 'message_dict', {'detail': exc.messages})) from exc


def _branch(org, value):
    item = Branch.objects.filter(pk=_uid(value, 'branch'), organization=org).first()
    if not item:
        raise ValidationError({'branch': 'Sucursal no disponible en esta clínica.'})
    return item


def _specialty_ids(raw):
    if type(raw) is not list:
        raise ValidationError({'specialties': 'Seleccione una lista de especialidades.'})
    ids = [_uid(x, 'specialties') for x in raw]
    if len(set(ids)) != len(ids):
        raise ValidationError({'specialties': 'Hay especialidades repetidas.'})
    specialties = list(Specialty.objects.filter(pk__in=ids, is_active=True))
    if len(specialties) != len(ids):
        raise ValidationError({'specialties': 'Una o más especialidades no están disponibles.'})
    return specialties


def _membership(org, user_id):
    return (Membership.objects.select_related('user').filter(
        user_id=_uid(user_id, 'user'), organization=org,
        roles__code='DENTIST', roles__is_active=True,
    ).distinct().first())


def _branch_ids(org, values, all_access):
    if type(values) is not list:
        raise ValidationError({'branches': 'Seleccione una lista de sucursales.'})
    ids = [_uid(x, 'branches') for x in values]
    if len(set(ids)) != len(ids):
        raise ValidationError({'branches': 'Hay sucursales duplicadas.'})
    branches = Branch.objects.filter(pk__in=ids, organization=org, is_active=True)
    if branches.count() != len(ids):
        raise ValidationError({'branches': 'Una o más sucursales no pertenecen a esta clínica o están inactivas.'})
    if not all_access and not ids:
        raise ValidationError({'branches': 'Seleccione al menos una sucursal.'})
    return ids


def _current_branches(org, member):
    if member.all_branches_access:
        return set(Branch.objects.filter(organization=org, is_active=True).values_list('pk', flat=True))
    return set(MembershipBranch.objects.filter(membership=member).values_list('branch_id', flat=True))


def _change_branches(org, member, branch_ids, all_access, professional):
    before = _current_branches(org, member)
    after = (set(Branch.objects.filter(organization=org, is_active=True).values_list('pk', flat=True))
             if all_access else set(branch_ids))
    removed = before - after
    if removed and Appointment.objects.filter(
        professional=professional, branch_id__in=removed,
        start_at__gte=timezone.now(), status__in=ACTIVE_BOOKINGS,
    ).exists():
        raise ValidationError({'branches': 'Hay citas futuras vigentes en una sucursal que intenta quitar.'})
    member.all_branches_access = all_access
    member.save(update_fields=['all_branches_access'])
    MembershipBranch.objects.filter(membership=member).delete()
    MembershipBranch.objects.bulk_create(
        [MembershipBranch(membership=member, branch_id=pk) for pk in branch_ids]
    )


def _pro_data(member, professional):
    user = member.user
    return {
        'user_id': str(user.pk), 'username': user.username,
        'full_name': f'{user.first_name} {user.last_name}'.strip() or user.username,
        'user_active': user.is_active,
        'membership_active': member.is_active,
        'professional_id': str(professional.pk) if professional else None,
        'rut': professional.rut if professional else '',
        'profession': professional.profession if professional else 'Cirujano dentista',
        'registration_number': professional.registration_number if professional else '',
        'is_active': professional.is_active if professional else False,
        'specialties': [str(x) for x in professional.specialties.values_list('pk', flat=True)] if professional else [],
        'branches': [str(x) for x in MembershipBranch.objects.filter(membership=member)
                     .values_list('branch_id', flat=True)],
        'all_branches_access': member.all_branches_access,
        'shared_profile': Membership.objects.filter(user=user).exclude(organization=member.organization).exists(),
    }


def _specialty_data(row):
    return {'id': str(row.pk), 'code': row.code, 'name': row.name,
            'description': row.description or '', 'is_active': row.is_active}


def _service_data(row):
    return {'id': str(row.pk), 'organization': str(row.organization_id),
            'code': row.code, 'name': row.name, 'category': row.category,
            'description': row.description, 'default_duration_minutes': row.default_duration_minutes,
            'is_active': row.is_active}


def _tariff_data(row):
    return {'id': str(row.pk), 'service': str(row.service_id), 'service_name': row.service.name,
            'service_code': row.service.code, 'branch': str(row.branch_id), 'branch_name': row.branch.name,
            'price_clp': row.price_clp, 'valid_from': row.valid_from.isoformat(),
            'valid_until': row.valid_until.isoformat() if row.valid_until else None,
            'is_active': row.is_active}


class ProfessionalsView(AdminBase):
    def get(self, request):
        org = _organization(request)
        memberships = (Membership.objects.filter(organization=org, roles__code='DENTIST',
                                               roles__is_active=True).select_related('user').distinct()
                       .order_by('user__first_name', 'user__username')[:500])
        pmap = {p.user_id: p for p in Professional.objects.filter(
            user_id__in=[m.user_id for m in memberships]).prefetch_related('specialties')}
        return Response({'results': [_pro_data(m, pmap.get(m.user_id)) for m in memberships]})

    @transaction.atomic
    def post(self, request):
        _allowed(request.data, {'organization', 'user', 'rut', 'profession', 'registration_number',
                                'specialties', 'branches', 'all_branches_access'})
        org = _organization(request, request.data.get('organization'))
        m = _membership(org, request.data.get('user'))
        if not m or not m.is_active or not m.user.is_active:
            raise ValidationError({'user': 'Cree primero un usuario activo con rol Odontólogo en esta clínica.'})
        m = Membership.objects.select_for_update().get(pk=m.pk)
        if (not request.user.is_superuser and
                Membership.objects.filter(user=m.user).exclude(organization=org).exists()):
            raise PermissionDenied('El usuario pertenece a varias clínicas; solo el superadministrador puede crear su perfil global.')
        if Professional.objects.filter(user=m.user).exists():
            raise ValidationError({'user': 'El usuario ya tiene perfil profesional. Edite su asignación.'})
        all_access = _boolean(request.data.get('all_branches_access', False), 'all_branches_access')
        branches = _branch_ids(org, request.data.get('branches', []), all_access)
        specialties = _specialty_ids(request.data.get('specialties', []))
        obj = Professional(
            user=m.user,
            rut=_text(request.data.get('rut'), 'rut', 20, required=True),
            profession=_text(request.data.get('profession', 'Cirujano dentista'), 'profession', 120, required=True),
            registration_number=_text(request.data.get('registration_number', ''), 'registration_number', 80),
            is_active=True,
        )
        _clean(obj)
        try:
            obj.save()
        except IntegrityError as exc:
            raise ValidationError({'user': 'No fue posible crear el perfil; verifique RUT y número de registro.'}) from exc
        obj.specialties.set(specialties)
        _change_branches(org, m, branches, all_access, obj)
        _audit(request, org, 'CREATE', 'PROFESSIONAL', obj, 'Perfil profesional creado',
               {'user_id': str(m.user_id), 'branch_ids': [str(x) for x in branches]})
        return Response(_pro_data(m, obj), status=status.HTTP_201_CREATED)


class ProfessionalDetailView(AdminBase):
    @transaction.atomic
    def patch(self, request, pk):
        _allowed(request.data, {'organization', 'rut', 'profession', 'registration_number',
                                'specialties', 'branches', 'all_branches_access', 'is_active'})
        org = _organization(request)
        obj = (Professional.objects.select_for_update().select_related('user')
               .filter(pk=_uid(pk, 'professional')).first())
        if obj is None:
            raise NotFound('Profesional no disponible.')
        m = _membership(org, obj.user_id)
        if m is None:
            raise NotFound('Profesional no disponible en esta clínica.')
        m = Membership.objects.select_for_update().get(pk=m.pk)
        shared = Membership.objects.filter(user_id=obj.user_id).exclude(organization=org).exists()
        global_fields = {'rut', 'profession', 'registration_number', 'specialties', 'is_active'}
        if shared and not request.user.is_superuser and global_fields.intersection(request.data):
            raise PermissionDenied('El perfil pertenece a varias clínicas; solo puede editar sus sucursales.')
        before = _pro_data(m, obj)
        all_access = _boolean(request.data.get('all_branches_access', m.all_branches_access), 'all_branches_access')
        raw_branches = request.data.get('branches', before['branches'])
        branches = _branch_ids(org, raw_branches, all_access)
        specialties = None
        if 'specialties' in request.data:
            specialties = _specialty_ids(request.data['specialties'])
        for field, limit in [('rut', 20), ('profession', 120), ('registration_number', 80)]:
            if field in request.data:
                setattr(obj, field, _text(request.data[field], field, limit, required=(field != 'registration_number')))
        if 'is_active' in request.data:
            active = _boolean(request.data['is_active'], 'is_active')
            if not active and Appointment.objects.filter(
                professional=obj, start_at__gte=timezone.now(), status__in=ACTIVE_BOOKINGS,
            ).exists():
                raise ValidationError({'is_active': 'El profesional tiene reservas futuras vigentes.'})
            obj.is_active = active
        _clean(obj)
        obj.save()
        if specialties is not None:
            obj.specialties.set(specialties)
        _change_branches(org, m, branches, all_access, obj)
        after = _pro_data(m, obj)
        _audit(request, org, 'UPDATE', 'PROFESSIONAL', obj, 'Perfil profesional actualizado',
               {'changed_fields': [field for field in after if before.get(field) != after.get(field)]})
        return Response(after)


class SpecialtiesView(AdminBase):
    def get(self, request):
        _organization(request)
        return Response({'results': [_specialty_data(x) for x in Specialty.objects.all().order_by('name')[:500]],
                         'can_manage': bool(request.user.is_superuser)})

    @transaction.atomic
    def post(self, request):
        _allowed(request.data, {'organization', 'code', 'name', 'description'})
        org = _organization(request, request.data.get('organization'))
        if not request.user.is_superuser:
            raise PermissionDenied('Solo el superadministrador puede editar el catálogo global de especialidades.')
        s = Specialty(code=_text(request.data.get('code'), 'code', 32, True).upper(),
                      name=_text(request.data.get('name'), 'name', 120, True),
                      description=_text(request.data.get('description', ''), 'description', 300))
        _clean(s)
        try:
            s.save()
        except IntegrityError as exc:
            raise ValidationError({'code': 'La especialidad ya existe.'}) from exc
        _audit(request, org, 'CREATE', 'SPECIALTY', s, 'Especialidad creada', {'code': s.code})
        return Response(_specialty_data(s), status=status.HTTP_201_CREATED)


class SpecialtyDetailView(AdminBase):
    @transaction.atomic
    def patch(self, request, pk):
        org = _organization(request)
        if not request.user.is_superuser:
            raise PermissionDenied('Solo el superadministrador puede editar el catálogo global de especialidades.')
        s = Specialty.objects.select_for_update().filter(pk=_uid(pk, 'specialty')).first()
        if s is None:
            raise NotFound('Especialidad no encontrada.')
        _allowed(request.data, {'name', 'description', 'is_active'})
        before = _specialty_data(s)
        for field, limit in [('name', 120), ('description', 300)]:
            if field in request.data:
                setattr(s, field, _text(request.data[field], field, limit, required=field=='name'))
        if 'is_active' in request.data:
            flag = _boolean(request.data['is_active'], 'is_active')
            if not flag and Professional.objects.filter(specialties=s, is_active=True).exists():
                raise ValidationError({'is_active': 'La especialidad está asignada a profesionales activos.'})
            s.is_active = flag
        _clean(s)
        s.save()
        _audit(request, org, 'UPDATE', 'SPECIALTY', s, 'Especialidad actualizada',
               {'changed_fields': [x for x in before if before[x] != _specialty_data(s).get(x)]})
        return Response(_specialty_data(s))


class ServicesView(AdminBase):
    def get(self, request):
        org = _organization(request)
        return Response({'results': [_service_data(s) for s in CatalogService.objects.filter(organization=org)[:500]]})

    @transaction.atomic
    def post(self, request):
        _allowed(request.data, {'organization', 'code', 'name', 'category', 'description',
                                'default_duration_minutes'})
        org = _organization(request, request.data.get('organization'))
        s = CatalogService(organization=org,
            code=_text(request.data.get('code'), 'code', 32, True).upper(),
            name=_text(request.data.get('name'), 'name', 160, True),
            category=_text(request.data.get('category', ''), 'category', 80),
            description=_text(request.data.get('description', ''), 'description', 500),
            default_duration_minutes=_positive(request.data.get('default_duration_minutes', 30),
                                                'default_duration_minutes', 5, 480))
        _clean(s)
        try:
            s.save()
        except IntegrityError as exc:
            raise ValidationError({'code': 'Ya existe una prestación con ese código en la clínica.'}) from exc
        _audit(request, org, 'CREATE', 'SERVICE', s, 'Prestación creada', {'code': s.code})
        return Response(_service_data(s), status=status.HTTP_201_CREATED)


class ServiceDetailView(AdminBase):
    @transaction.atomic
    def patch(self, request, pk):
        org = _organization(request)
        s = CatalogService.objects.select_for_update().filter(pk=_uid(pk, 'service'), organization=org).first()
        if s is None:
            raise NotFound('Prestación no disponible en esta clínica.')
        _allowed(request.data, {'name', 'category', 'description', 'default_duration_minutes', 'is_active'})
        before = _service_data(s)
        for field, limit in [('name', 160), ('category', 80), ('description', 500)]:
            if field in request.data:
                setattr(s, field, _text(request.data[field], field, limit, required=(field=='name')))
        if 'default_duration_minutes' in request.data:
            s.default_duration_minutes = _positive(request.data['default_duration_minutes'],
                                                   'default_duration_minutes', 5, 480)
        if 'is_active' in request.data:
            s.is_active = _boolean(request.data['is_active'], 'is_active')
        _clean(s)
        s.save()
        _audit(request, org, 'UPDATE', 'SERVICE', s, 'Prestación actualizada',
               {'changed_fields': [k for k in before if before[k] != _service_data(s).get(k)]})
        return Response(_service_data(s))


def _overlaps(qs, start, end):
    for tariff in qs:
        if start <= (tariff.valid_until or date.max) and tariff.valid_from <= (end or date.max):
            yield tariff


class TariffsView(AdminBase):
    def get(self, request):
        org = _organization(request)
        qs = CatalogTariff.objects.filter(service__organization=org).select_related('service', 'branch')
        raw_branch = request.query_params.get('branch')
        if raw_branch:
            b = _branch(org, raw_branch)
            qs = qs.filter(branch=b)
        return Response({'results': [_tariff_data(t) for t in qs[:1000]]})

    @transaction.atomic
    def post(self, request):
        _allowed(request.data, {'organization', 'service', 'branch', 'price_clp', 'valid_from',
                                'valid_until', 'replace_previous'})
        org = _organization(request, request.data.get('organization'))
        s = CatalogService.objects.select_for_update().filter(
            organization=org, pk=_uid(request.data.get('service'), 'service'), is_active=True).first()
        if s is None:
            raise ValidationError({'service': 'Prestación no disponible en la clínica.'})
        b = _branch(org, request.data.get('branch'))
        if not b.is_active:
            raise ValidationError({'branch': 'La sucursal está inactiva.'})
        value = _positive(request.data.get('price_clp'), 'price_clp', 0)
        first = _date(request.data.get('valid_from'), 'valid_from')
        last = _date(request.data.get('valid_until'), 'valid_until', blank=True)
        if last and last < first:
            raise ValidationError({'valid_until': 'La vigencia final antecede a la inicial.'})
        if first < timezone.localdate():
            raise ValidationError({'valid_from': 'No se pueden crear aranceles retroactivos.'})
        replace = _boolean(request.data.get('replace_previous', True), 'replace_previous')
        existing = list(CatalogTariff.objects.select_for_update().filter(
            service=s, branch=b, is_active=True))
        collisions = list(_overlaps(existing, first, last))
        closed_prior_ids = []
        if collisions:
            # Al crear una revisión futura, finalizar el tramo anterior sin alterar su precio.
            prior = [t for t in collisions if t.valid_from < first]
            other = [t for t in collisions if t.valid_from >= first]
            if not replace or other or len(prior) != len(collisions):
                raise ValidationError({'valid_from': 'Hay un arancel vigente solapado. Ajuste su vigencia.'})
            for prev in prior:
                prev.valid_until = first - timedelta(days=1)
                _clean(prev)
                prev.save(update_fields=['valid_until'])
                closed_prior_ids.append(str(prev.pk))
        row = CatalogTariff(service=s, branch=b, price_clp=value, valid_from=first,
                            valid_until=last, is_active=True)
        _clean(row)
        try:
            row.save()
        except IntegrityError as exc:
            raise ValidationError({'valid_from': 'Ya existe un arancel con esa fecha de inicio.'}) from exc
        _audit(request, org, 'CREATE', 'TARIFF', row, 'Arancel registrado',
               {'service': str(s.pk), 'branch': str(b.pk), 'price_clp': value,
                'valid_from': first.isoformat(), 'closed_prior_tariffs': closed_prior_ids})
        return Response(_tariff_data(row), status=status.HTTP_201_CREATED)


class TariffDetailView(AdminBase):
    @transaction.atomic
    def patch(self, request, pk):
        org = _organization(request)
        row = (CatalogTariff.objects.select_for_update().select_related('service', 'branch')
               .filter(pk=_uid(pk, 'tariff'), service__organization=org).first())
        if row is None:
            raise NotFound('Arancel no disponible en esta clínica.')
        _allowed(request.data, {'is_active', 'valid_until'})
        if 'is_active' in request.data:
            row.is_active = _boolean(request.data['is_active'], 'is_active')
        if 'valid_until' in request.data:
            new_until = _date(request.data['valid_until'], 'valid_until', blank=True)
            if new_until and new_until < row.valid_from:
                raise ValidationError({'valid_until': 'Vigencia inválida.'})
            if new_until and new_until < timezone.localdate() - timedelta(days=1):
                raise ValidationError({'valid_until': 'No se permite modificar la vigencia histórica.'})
            if new_until is None and CatalogTariff.objects.filter(
                service=row.service, branch=row.branch, is_active=True,
            ).exclude(pk=row.pk).filter(valid_from__gte=row.valid_from).exists():
                raise ValidationError({'valid_until': 'Extender la vigencia solaparía otro arancel.'})
            row.valid_until = new_until
        if row.is_active:
            others = CatalogTariff.objects.select_for_update().filter(
                service=row.service, branch=row.branch, is_active=True).exclude(pk=row.pk)
            if list(_overlaps(others, row.valid_from, row.valid_until)):
                raise ValidationError({'valid_until': 'La vigencia se superpone con otro arancel.'})
        _clean(row)
        row.save()
        _audit(request, org, 'UPDATE', 'TARIFF', row, 'Arancel actualizado',
               {'is_active': row.is_active, 'valid_until': row.valid_until.isoformat() if row.valid_until else None})
        return Response(_tariff_data(row))

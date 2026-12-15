"""Administración de jornadas y bloqueos del DIS (sin tablas nuevas).

API independiente: no altera las rutas existentes de appointments/availability.
Solo administradores de la organización y superusuarios pueden operar.
"""
from datetime import date, datetime, time
from uuid import UUID
from zoneinfo import ZoneInfo

from django.conf import settings
from django.db import transaction
from django.core.exceptions import ValidationError as DjangoValidationError
from django.db.models import Q
from django.utils import timezone
from rest_framework import status
from rest_framework.exceptions import NotFound, PermissionDenied, ValidationError
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.services import get_user_active_memberships
from apps.organizations.models import Branch
from apps.professionals.models import Professional
from apps.appointments.availability import _valid_local_time, professional_can_work_in_branch
from apps.appointments.models import ProfessionalSchedule, ProfessionalUnavailability
from apps.bookings.models import Appointment


ACTIVE_STATES = (
    Appointment.Status.SCHEDULED,
    Appointment.Status.CONFIRMED,
    Appointment.Status.ARRIVED,
    Appointment.Status.WAITING,
    Appointment.Status.IN_PROGRESS,
    Appointment.Status.COMPLETED,
)


def _uuid(value, field):
    try:
        return UUID(str(value))
    except (TypeError, ValueError, AttributeError) as exc:
        raise ValidationError({field: 'Indique un UUID válido.'}) from exc


def _date(value, field, nullable=False):
    if (nullable and (value is None or value == '')):
        return None
    try:
        candidate = date.fromisoformat(str(value))
        if candidate.isoformat() != value:
            raise ValueError()
        return candidate
    except (TypeError, ValueError) as exc:
        raise ValidationError({field: 'Use una fecha válida en formato AAAA-MM-DD.'}) from exc


def _time(value, field):
    try:
        candidate = time.fromisoformat(str(value))
        if candidate.second or candidate.microsecond:
            raise ValueError()
        return candidate
    except (TypeError, ValueError) as exc:
        raise ValidationError({field: 'Indique una hora válida en formato HH:MM.'}) from exc


def _bool(value, field):
    if type(value) is not bool:
        raise ValidationError({field: 'Debe ser verdadero o falso.'})
    return value


def _branch_admin(user, branch):
    if not user or not user.is_authenticated or not user.is_active:
        return False
    if not branch.is_active or not branch.organization.is_active:
        return False
    if user.is_superuser:
        return True
    memberships = (
        get_user_active_memberships(user)
        .filter(organization_id=branch.organization_id, roles__code='ADMIN', roles__is_active=True)
        .distinct()
    )
    return memberships.exists()


def _authorized_branch(request, branch_id):
    branch = Branch.objects.select_related('organization').filter(pk=_uuid(branch_id, 'branch')).first()
    if not branch:
        raise NotFound('Sucursal no encontrada.')
    if not _branch_admin(request.user, branch):
        raise PermissionDenied('No está autorizado para administrar los horarios de esta clínica.')
    return branch


def _professional(professional_id, branch):
    professional = Professional.objects.select_related('user').filter(
        pk=_uuid(professional_id, 'professional'), is_active=True,
    ).first()
    if not professional or not professional_can_work_in_branch(professional, branch):
        raise ValidationError({'professional': 'El profesional no está habilitado en esta sucursal.'})
    return professional


def _is_intersecting_period(a_start, a_end, b_start, b_end):
    return a_start <= (b_end or date.max) and b_start <= (a_end or date.max)


def _overlap(a_start, a_end, b_start, b_end):
    return a_start < b_end and b_start < a_end


def _require_valid_schedule(values, pk=None):
    if not 0 <= values['weekday'] <= 6:
        raise ValidationError({'weekday': 'El día debe estar entre 0 (lunes) y 6 (domingo).'})
    if values['start_time'] >= values['end_time']:
        raise ValidationError({'end_time': 'La hora de término debe ser posterior a la de inicio.'})
    if values['valid_until'] and values['valid_until'] < values['valid_from']:
        raise ValidationError({'valid_until': 'La fecha de término no puede ser anterior al inicio.'})
    if not values['is_active']:
        return
    other_rows = ProfessionalSchedule.objects.filter(
        professional=values['professional'], weekday=values['weekday'], is_active=True,
    )
    if pk:
        other_rows = other_rows.exclude(pk=pk)
    for row in other_rows:
        if (_is_intersecting_period(values['valid_from'], values['valid_until'], row.valid_from, row.valid_until)
                and _overlap(values['start_time'], values['end_time'], row.start_time, row.end_time)):
            raise ValidationError({'start_time': 'Ya existe una jornada superpuesta de este profesional, incluso en otra sucursal.'})


def _serialize_schedule(row):
    return {
        'id': str(row.pk), 'professional': str(row.professional_id), 'branch': str(row.branch_id),
        'weekday': row.weekday, 'start_time': row.start_time.strftime('%H:%M'),
        'end_time': row.end_time.strftime('%H:%M'),
        'valid_from': row.valid_from.isoformat(),
        'valid_until': row.valid_until.isoformat() if row.valid_until else None,
        'is_active': row.is_active,
    }


def _clean_model(row):
    try:
        row.full_clean()
    except DjangoValidationError as exc:
        raise ValidationError(getattr(exc, 'message_dict', {'detail': exc.messages})) from exc


def _serialize_block(row):
    local = ZoneInfo(settings.TIME_ZONE)
    result = {
        'id': str(row.pk), 'professional': str(row.professional_id),
        'branch': str(row.branch_id) if row.branch_id else None,
        'start_at': row.start_at.astimezone(local).isoformat(timespec='seconds'),
        'end_at': row.end_at.astimezone(local).isoformat(timespec='seconds'),
        'is_active': row.is_active,
        'reason': str(getattr(row, 'reason', '') or ''),
        'notes': str(getattr(row, 'notes', '') or ''),
    }
    return result


def _read_schedule_data(data, branch, current=None):
    if current and str(current.branch_id) != str(branch.pk):
        raise PermissionDenied('No puede mover jornadas entre sucursales.')
    professional_id = data.get('professional', str(current.professional_id) if current else None)
    if current and str(professional_id) != str(current.professional_id):
        raise ValidationError({'professional': 'No se puede cambiar el profesional; cree otra jornada.'})
    try:
        weekday = int(data.get('weekday', current.weekday if current else ''))
    except (ValueError, TypeError) as exc:
        raise ValidationError({'weekday': 'Indique un día entre 0 y 6.'}) from exc
    values = {
        'branch': branch,
        'professional': _professional(professional_id, branch),
        'weekday': weekday,
        'start_time': _time(data.get('start_time', current.start_time.strftime('%H:%M') if current else None), 'start_time'),
        'end_time': _time(data.get('end_time', current.end_time.strftime('%H:%M') if current else None), 'end_time'),
        'valid_from': _date(data.get('valid_from', current.valid_from.isoformat() if current else None), 'valid_from'),
        'valid_until': _date(data.get('valid_until', current.valid_until.isoformat() if current and current.valid_until else None), 'valid_until', nullable=True),
        'is_active': _bool(data.get('is_active', current.is_active if current else True), 'is_active'),
    }
    # Algunas instalaciones de appointments guardan además la organización en la jornada.
    if 'organization' in {field.name for field in ProfessionalSchedule._meta.concrete_fields}:
        values['organization'] = branch.organization
    return values


def _protect_future_bookings(row, values):
    """No dejar citas futuras desprotegidas al cambiar o desactivar una jornada."""
    now = timezone.now()
    local = ZoneInfo(settings.TIME_ZONE)
    # Solo citas del profesional/sucursal editados; las otras jornadas también cuentan.
    appointments = Appointment.objects.filter(
        professional_id=row.professional_id, branch_id=row.branch_id,
        status__in=ACTIVE_STATES, start_at__gte=now,
    ).order_by('start_at')
    alternatives = ProfessionalSchedule.objects.filter(
        professional_id=row.professional_id, branch_id=row.branch_id,
        is_active=True,
    ).exclude(pk=row.pk)
    for booking in appointments:
        start = booking.start_at.astimezone(local)
        end = booking.end_at.astimezone(local)
        booking_date = start.date()
        if booking_date.weekday() != row.weekday:
            continue
        if not (row.valid_from <= booking_date <= (row.valid_until or date.max)):
            continue
        # Un cambio que no afecta al intervalo de la cita no representa un riesgo.
        if not (row.start_time <= start.time().replace(tzinfo=None)
                and end.date() == start.date() and end.time().replace(tzinfo=None) <= row.end_time):
            continue
        covered = (
            values['is_active'] and values['weekday'] == booking_date.weekday()
            and values['valid_from'] <= booking_date <= (values['valid_until'] or date.max)
            and values['start_time'] <= start.time().replace(tzinfo=None)
            and end.time().replace(tzinfo=None) <= values['end_time']
        )
        if not covered:
            covered = any(
                alt.weekday == booking_date.weekday()
                and alt.valid_from <= booking_date <= (alt.valid_until or date.max)
                and alt.start_time <= start.time().replace(tzinfo=None)
                and end.time().replace(tzinfo=None) <= alt.end_time
                for alt in alternatives
            )
        if not covered:
            raise ValidationError({'detail': 'Esta modificación dejaría una cita futura sin jornada. Reprograme esa cita primero.'})


def _get_schedule_for_branch(request, pk):
    row = ProfessionalSchedule.objects.select_related('branch__organization', 'professional__user').filter(pk=_uuid(pk, 'id')).first()
    if not row:
        raise NotFound('Jornada no encontrada.')
    _authorized_branch(request, row.branch_id)
    return row


def _get_block_for_branch(request, pk):
    row = ProfessionalUnavailability.objects.select_related('organization', 'branch').filter(pk=_uuid(pk, 'id')).first()
    if not row or row.branch_id is None:
        raise NotFound('Bloqueo no encontrado para una sucursal.')
    _authorized_branch(request, row.branch_id)
    return row


class ScheduleListView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        branch = _authorized_branch(request, request.query_params.get('branch'))
        professional = _professional(request.query_params.get('professional'), branch)
        records = ProfessionalSchedule.objects.filter(branch=branch, professional=professional).order_by('weekday', 'start_time')
        return Response([_serialize_schedule(row) for row in records])

    @transaction.atomic
    def post(self, request):
        branch = _authorized_branch(request, request.data.get('branch'))
        values = _read_schedule_data(request.data, branch)
        # Serializa ediciones simultáneas del mismo profesional.
        Professional.objects.select_for_update().get(pk=values['professional'].pk)
        _require_valid_schedule(values)
        row = ProfessionalSchedule(**values)
        _clean_model(row)
        row.save()
        return Response(_serialize_schedule(row), status=status.HTTP_201_CREATED)


class ScheduleDetailView(APIView):
    permission_classes = [IsAuthenticated]

    @transaction.atomic
    def patch(self, request, pk):
        row = _get_schedule_for_branch(request, pk)
        Professional.objects.select_for_update().get(pk=row.professional_id)
        row = ProfessionalSchedule.objects.select_for_update().get(pk=row.pk)
        values = _read_schedule_data(request.data, row.branch, row)
        _require_valid_schedule(values, pk=row.pk)
        _protect_future_bookings(row, values)
        for key, value in values.items():
            setattr(row, key, value)
        _clean_model(row)
        row.save()
        return Response(_serialize_schedule(row))

    @transaction.atomic
    def delete(self, request, pk):
        row = _get_schedule_for_branch(request, pk)
        Professional.objects.select_for_update().get(pk=row.professional_id)
        row = ProfessionalSchedule.objects.select_for_update().get(pk=row.pk)
        values = {name: getattr(row, name) for name in ('professional', 'branch', 'weekday', 'start_time', 'end_time', 'valid_from', 'valid_until')}
        values['is_active'] = False
        _protect_future_bookings(row, values)
        row.is_active = False
        row.save(update_fields=['is_active'])
        return Response(_serialize_schedule(row))


def _read_block_data(data, branch, current=None):
    professional_id = data.get('professional', str(current.professional_id) if current else None)
    if current and str(professional_id) != str(current.professional_id):
        raise ValidationError({'professional': 'No se puede cambiar el profesional.'})
    professional = _professional(professional_id, branch)
    if current:
        start_default = current.start_at.astimezone(ZoneInfo(settings.TIME_ZONE))
        end_default = current.end_at.astimezone(ZoneInfo(settings.TIME_ZONE))
    else:
        start_default = end_default = None
    day = _date(data.get('date', start_default.date().isoformat() if current else None), 'date')
    start_time = _time(data.get('start_time', start_default.strftime('%H:%M') if current else None), 'start_time')
    end_time = _time(data.get('end_time', end_default.strftime('%H:%M') if current else None), 'end_time')
    if start_time >= end_time:
        raise ValidationError({'end_time': 'El término debe ser posterior al inicio.'})
    tz = ZoneInfo(settings.TIME_ZONE)
    start_at = _valid_local_time(datetime.combine(day, start_time), tz)
    end_at = _valid_local_time(datetime.combine(day, end_time), tz)
    if not start_at or not end_at:
        raise ValidationError({'date': 'La hora no es válida por cambio de horario de verano/invierno.'})
    reason = str(data.get('reason', getattr(current, 'reason', '') if current else '')).strip()
    notes = str(data.get('notes', getattr(current, 'notes', '') if current else '')).strip()
    if len(reason) > 120 or len(notes) > 250:
        raise ValidationError({'detail': 'El motivo o la nota superan el máximo de caracteres.'})
    active = _bool(data.get('is_active', current.is_active if current else True), 'is_active')
    return dict(
        organization=branch.organization, branch=branch, professional=professional,
        start_at=start_at, end_at=end_at, reason=reason or 'Bloqueo administrativo',
        notes=notes, is_active=active,
    )


def _protect_blocked_bookings(values, skip_pk=None):
    if not values['is_active']:
        return
    block_clash = ProfessionalUnavailability.objects.filter(
        professional=values['professional'], organization=values['organization'],
        is_active=True, start_at__lt=values['end_at'], end_at__gt=values['start_at'],
    ).filter(Q(branch=values['branch']) | Q(branch__isnull=True))
    if skip_pk:
        block_clash = block_clash.exclude(pk=skip_pk)
    if block_clash.exists():
        raise ValidationError({'detail': 'Ya existe un bloqueo superpuesto para el profesional.'})

    clash = Appointment.objects.filter(
        branch=values['branch'], professional=values['professional'],
        status__in=ACTIVE_STATES,
        start_at__lt=values['end_at'], end_at__gt=values['start_at'],
    )
    # No se bloquean citas pasadas por conservar la trazabilidad.
    clash = clash.filter(end_at__gt=timezone.now())
    if clash.exists():
        raise ValidationError({'detail': 'Este bloqueo se cruza con una reserva existente. Reprograme o cancele la cita antes.'})


def _block_payload_for_model(values):
    names = {field.name for field in ProfessionalUnavailability._meta.concrete_fields}
    return {key: value for key, value in values.items() if key in names}


def _block_reason_choices():
    """Expone los valores aceptados por ProfessionalUnavailability.reason.

    El frontend debe enviar el valor almacenado (por ejemplo OTHER), no la
    etiqueta traducida (por ejemplo «Otros»). No se duplican las opciones.
    """
    field = ProfessionalUnavailability._meta.get_field('reason')
    return [
        {'value': str(value), 'label': str(label)}
        for value, label in field.flatchoices
        if value is not None and str(value) != ''
    ]


class BlockReasonChoicesView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        _authorized_branch(request, request.query_params.get('branch'))
        return Response(_block_reason_choices())


class BlockListView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        branch = _authorized_branch(request, request.query_params.get('branch'))
        professional = _professional(request.query_params.get('professional'), branch)
        records = ProfessionalUnavailability.objects.filter(
            professional=professional, organization=branch.organization,
        ).filter(Q(branch=branch) | Q(branch__isnull=True)).order_by('-start_at')[:300]
        return Response([_serialize_block(row) for row in records])

    @transaction.atomic
    def post(self, request):
        branch = _authorized_branch(request, request.data.get('branch'))
        values = _read_block_data(request.data, branch)
        Professional.objects.select_for_update().get(pk=values['professional'].pk)
        _protect_blocked_bookings(values)
        row = ProfessionalUnavailability(**_block_payload_for_model(values))
        _clean_model(row)
        row.save()
        return Response(_serialize_block(row), status=status.HTTP_201_CREATED)


class BlockDetailView(APIView):
    permission_classes = [IsAuthenticated]

    @transaction.atomic
    def patch(self, request, pk):
        row = _get_block_for_branch(request, pk)
        Professional.objects.select_for_update().get(pk=row.professional_id)
        row = ProfessionalUnavailability.objects.select_for_update().get(pk=row.pk)
        values = _read_block_data(request.data, row.branch, row)
        _protect_blocked_bookings(values, skip_pk=row.pk)
        for key, value in _block_payload_for_model(values).items():
            setattr(row, key, value)
        _clean_model(row)
        row.save()
        return Response(_serialize_block(row))

    @transaction.atomic
    def delete(self, request, pk):
        row = _get_block_for_branch(request, pk)
        row.is_active = False
        row.save(update_fields=['is_active'])
        return Response(_serialize_block(row))

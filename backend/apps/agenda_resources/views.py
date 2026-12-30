"""API REST de agenda de profesionales y sillones odontológicos (es-CL)."""
from calendar import monthrange
from datetime import date, datetime, time, timedelta
from uuid import UUID
from zoneinfo import ZoneInfo

from django.conf import settings
from django.db import IntegrityError, transaction
from django.db.models import Q
from django.utils import timezone
from rest_framework import status
from rest_framework.exceptions import NotFound, PermissionDenied, ValidationError
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.services import get_user_active_memberships
from apps.appointments.availability import _valid_local_time, professional_can_work_in_branch
from apps.appointments.models import ProfessionalSchedule, ProfessionalUnavailability
from apps.bookings.models import Appointment
from apps.bookings.permissions import user_can_manage_booking
from apps.organizations.models import Branch
from apps.professionals.models import Professional

from .models import BranchAgendaSettings, DentalChair, ChairAssignment, SlotHold, AppointmentChair
from .services import ACTIVE_BOOKINGS, _assignment_covers, chairs_required, obtain_hold


TZ = ZoneInfo(settings.TIME_ZONE)


def _uuid(raw, field):
    try:
        return UUID(str(raw))
    except (ValueError, TypeError, AttributeError) as exc:
        raise ValidationError({field: 'Indique un identificador válido.'}) from exc


def _branch(raw):
    obj = Branch.objects.select_related('organization').filter(pk=_uuid(raw, 'branch')).first()
    if not obj or not obj.is_active or not obj.organization.is_active:
        raise NotFound('Sucursal no disponible.')
    return obj


def _admin(user, branch):
    if not user or not user.is_authenticated or not user.is_active:
        return False
    if user.is_superuser:
        return True
    return get_user_active_memberships(user).filter(
        organization_id=branch.organization_id, roles__code='ADMIN', roles__is_active=True,
    ).exists()


def _require_admin(user, branch):
    if not _admin(user, branch):
        raise PermissionDenied('Solo administración puede configurar sillones y jornadas.')


def _professional(raw, branch, user):
    obj = Professional.objects.select_related('user').filter(pk=_uuid(raw, 'professional'), is_active=True).first()
    if not obj or not professional_can_work_in_branch(obj, branch):
        raise ValidationError({'professional': 'El profesional no está habilitado en esta sucursal.'})
    if not (user_can_manage_booking(user, branch) or obj.user_id == user.pk):
        raise PermissionDenied('No tiene permiso para consultar la agenda de este profesional.')
    return obj


def _date(raw, field):
    try:
        d = date.fromisoformat(str(raw))
        if d.isoformat() != raw:
            raise ValueError()
        return d
    except (ValueError, TypeError) as exc:
        raise ValidationError({field: 'Use una fecha AAAA-MM-DD válida.'}) from exc


def _datetime(raw, field):
    try:
        result = datetime.fromisoformat(str(raw).replace('Z', '+00:00'))
        if timezone.is_naive(result):
            raise ValueError()
        return result
    except (TypeError, ValueError) as exc:
        raise ValidationError({field: 'Incluya fecha, hora y zona horaria válidas.'}) from exc


def _clock(raw, field):
    try:
        result = time.fromisoformat(str(raw))
        if result.second or result.microsecond:
            raise ValueError()
        return result
    except (TypeError, ValueError) as exc:
        raise ValidationError({field: 'Use una hora HH:MM válida.'}) from exc


def _positive_duration(raw):
    try:
        duration = int(raw)
    except (TypeError, ValueError) as exc:
        raise ValidationError({'duration': 'Duración inválida.'}) from exc
    if duration not in (15, 30, 45, 60, 90, 120):
        raise ValidationError({'duration': 'Duraciones permitidas: 15, 30, 45, 60, 90 y 120 minutos.'})
    return duration


def _chair_dict(c):
    return {'id': str(c.pk), 'branch': str(c.branch_id), 'name': c.name, 'is_active': c.is_active}


def _assignment_dict(a):
    return {
        'id': str(a.pk), 'chair': str(a.chair_id), 'professional': str(a.professional_id),
        'weekday': a.weekday, 'start_time': a.start_time.strftime('%H:%M'),
        'end_time': a.end_time.strftime('%H:%M'), 'valid_from': a.valid_from.isoformat(),
        'valid_until': a.valid_until.isoformat() if a.valid_until else None,
        'is_active': a.is_active,
    }


def _serialize_hold(hold):
    return {'token': str(hold.pk), 'expires_at': hold.expires_at.isoformat(),
            'start_at': hold.start_at.isoformat(), 'end_at': hold.end_at.isoformat(),
            'chair': str(hold.chair_id) if hold.chair_id else None}


class SettingsView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        branch = _branch(request.query_params.get('branch'))
        if not user_can_manage_booking(request.user, branch) and not _admin(request.user, branch):
            raise PermissionDenied('Acceso restringido a la sucursal.')
        return Response({'branch': str(branch.pk), 'use_chairs': chairs_required(branch),
                         'can_edit': _admin(request.user, branch)})

    @transaction.atomic
    def patch(self, request):
        branch = _branch(request.data.get('branch'))
        _require_admin(request.user, branch)
        Branch.objects.select_for_update().get(pk=branch.pk)
        value = request.data.get('use_chairs')
        if type(value) is not bool:
            raise ValidationError({'use_chairs': 'Indique verdadero o falso.'})
        # Bloquear cambios con citas futuras: evita dejar reservas anteriores sin sillón.
        prior = chairs_required(branch)
        if prior != value and Appointment.objects.filter(
            branch=branch, status__in=ACTIVE_BOOKINGS, start_at__gte=timezone.now(),
        ).exists():
            raise ValidationError({'use_chairs': 'Hay citas futuras vigentes. Reprográmelas o migre su asignación antes de cambiar esta opción.'})
        obj, _ = BranchAgendaSettings.objects.select_for_update().get_or_create(branch=branch)
        obj.use_chairs = value
        obj.save()
        return Response({'branch': str(branch.pk), 'use_chairs': obj.use_chairs, 'can_edit': True})


class ChairsView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        branch = _branch(request.query_params.get('branch'))
        if not user_can_manage_booking(request.user, branch):
            raise PermissionDenied('No tiene acceso a los recursos de esta sucursal.')
        return Response([_chair_dict(c) for c in DentalChair.objects.filter(branch=branch)])

    @transaction.atomic
    def post(self, request):
        branch = _branch(request.data.get('branch'))
        _require_admin(request.user, branch)
        name = str(request.data.get('name') or '').strip()
        if not 1 <= len(name) <= 60:
            raise ValidationError({'name': 'Nombre obligatorio (máximo 60 caracteres).'})
        if DentalChair.objects.filter(branch=branch, name__iexact=name).exists():
            raise ValidationError({'name': 'Ya existe un sillón con este nombre en la sucursal.'})
        try:
            chair = DentalChair.objects.create(branch=branch, name=name)
        except IntegrityError as exc:
            raise ValidationError({'name': 'Sillón duplicado.'}) from exc
        return Response(_chair_dict(chair), status=201)


class ChairDetailView(APIView):
    permission_classes = [IsAuthenticated]

    @transaction.atomic
    def patch(self, request, pk):
        chair = DentalChair.objects.select_related('branch', 'branch__organization').filter(pk=pk).first()
        if not chair:
            raise NotFound('Sillón no encontrado.')
        _require_admin(request.user, chair.branch)
        if set(request.data) - {'name', 'is_active'}:
            raise ValidationError({'detail': 'Campos no permitidos.'})
        if 'name' in request.data:
            name = str(request.data['name']).strip()
            if not 1 <= len(name) <= 60:
                raise ValidationError({'name': 'Nombre inválido.'})
            if DentalChair.objects.filter(branch=chair.branch, name__iexact=name).exclude(pk=chair.pk).exists():
                raise ValidationError({'name': 'El nombre ya está utilizado.'})
            chair.name = name
        if 'is_active' in request.data:
            enabled = request.data['is_active']
            if type(enabled) is not bool:
                raise ValidationError({'is_active': 'Indique verdadero o falso.'})
            if not enabled and AppointmentChair.objects.filter(
                chair=chair, is_active=True, start_at__gte=timezone.now(),
            ).exists():
                raise ValidationError({'is_active': 'El sillón tiene reservas futuras activas.'})
            chair.is_active = enabled
        chair.save()
        return Response(_chair_dict(chair))


def _assignment_values(data, branch):
    c = DentalChair.objects.filter(pk=_uuid(data.get('chair'), 'chair'), branch=branch, is_active=True).first()
    if not c:
        raise ValidationError({'chair': 'Sillón no disponible en esta sucursal.'})
    p = _professional(data.get('professional'), branch, data['_user'])
    weekday = data.get('weekday')
    if type(weekday) is not int or weekday < 0 or weekday > 6:
        raise ValidationError({'weekday': 'Ingrese lunes=0 a domingo=6.'})
    start, end = _clock(data.get('start_time'), 'start_time'), _clock(data.get('end_time'), 'end_time')
    if start >= end:
        raise ValidationError({'end_time': 'La hora de término debe ser posterior.'})
    valid_from = _date(data.get('valid_from'), 'valid_from')
    valid_until = _date(data['valid_until'], 'valid_until') if data.get('valid_until') else None
    if valid_until and valid_until < valid_from:
        raise ValidationError({'valid_until': 'Vigencia inválida.'})
    return dict(chair=c, professional=p, weekday=weekday, start_time=start,
                end_time=end, valid_from=valid_from, valid_until=valid_until, is_active=True)


def _intersects(a, b):
    return (a['valid_from'] <= (b.valid_until or date.max)
            and b.valid_from <= (a['valid_until'] or date.max)
            and a['start_time'] < b.end_time and a['end_time'] > b.start_time)


class AssignmentsView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        branch = _branch(request.query_params.get('branch'))
        if not user_can_manage_booking(request.user, branch):
            raise PermissionDenied('No está autorizado.')
        rows = ChairAssignment.objects.select_related('chair').filter(chair__branch=branch)
        return Response([_assignment_dict(a) for a in rows])

    @transaction.atomic
    def post(self, request):
        branch = _branch(request.data.get('branch'))
        _require_admin(request.user, branch)
        values = _assignment_values({**request.data, '_user': request.user}, branch)
        # Serializa asignaciones simultáneas del mismo sillón.
        DentalChair.objects.select_for_update().get(pk=values['chair'].pk)
        existing = ChairAssignment.objects.filter(chair=values['chair'], weekday=values['weekday'], is_active=True)
        if any(_intersects(values, row) for row in existing):
            raise ValidationError({'start_time': 'El sillón ya está asignado durante esa franja horaria.'})
        a = ChairAssignment.objects.create(**values)
        return Response(_assignment_dict(a), status=201)


class AssignmentDetailView(APIView):
    permission_classes = [IsAuthenticated]

    @transaction.atomic
    def delete(self, request, pk):
        a = ChairAssignment.objects.select_related('chair', 'chair__branch').filter(pk=pk).first()
        if not a:
            raise NotFound('Asignación no encontrada.')
        _require_admin(request.user, a.chair.branch)
        if AppointmentChair.objects.filter(
            chair=a.chair, appointment__professional=a.professional,
            is_active=True, start_at__gte=timezone.now(),
        ).exists():
            raise ValidationError({'detail': 'Hay citas futuras en este sillón para el profesional. Reprográmelas primero.'})
        a.is_active = False
        a.save(update_fields=['is_active'])
        return Response(_assignment_dict(a))


def _original_booking(raw, branch, professional):
    if raw is None or raw == '':
        return None
    booked = Appointment.objects.filter(
        pk=_uuid(raw, 'booking'), branch=branch, professional=professional,
        status__in=(Appointment.Status.SCHEDULED, Appointment.Status.CONFIRMED),
    ).first()
    if booked is None:
        raise ValidationError({'booking': 'No se puede reprogramar esta cita.'})
    return booked


def _day_slots(professional, branch, selected_day, duration, exclude_booking_id=None):
    """Incluye ocupados (rojos) y libres (verdes); sin jornada = sin bloques."""
    schedules = ProfessionalSchedule.objects.filter(
        professional=professional, branch=branch, is_active=True, weekday=selected_day.weekday(),
        valid_from__lte=selected_day,
    ).filter(Q(valid_until__isnull=True) | Q(valid_until__gte=selected_day))
    if not schedules.exists():
        return [], False
    low = datetime.combine(selected_day, time.min, tzinfo=TZ) - timedelta(days=1)
    high = low + timedelta(days=3)
    appointments_qs = Appointment.objects.filter(
        professional=professional, status__in=ACTIVE_BOOKINGS,
        start_at__lt=high, end_at__gt=low,
    )
    if exclude_booking_id:
        appointments_qs=appointments_qs.exclude(pk=exclude_booking_id)
    appointments = list(appointments_qs.values_list('start_at', 'end_at'))
    holds = list(SlotHold.blocking().filter(
        professional=professional, start_at__lt=high, end_at__gt=low,
    ).values_list('start_at', 'end_at'))
    absences = list(ProfessionalUnavailability.objects.filter(
        professional=professional, organization_id=branch.organization_id, is_active=True,
        start_at__lt=high, end_at__gt=low,
    ).filter(Q(branch__isnull=True) | Q(branch=branch)).values_list('start_at', 'end_at'))
    with_chairs = chairs_required(branch)
    assigned = list(ChairAssignment.objects.select_related('chair').filter(
        professional=professional, chair__branch=branch, chair__is_active=True,
        is_active=True, weekday=selected_day.weekday(),valid_from__lte=selected_day,
    ).filter(Q(valid_until__isnull=True)|Q(valid_until__gte=selected_day))) if with_chairs else []
    occupancy_qs = AppointmentChair.objects.filter(
        chair__branch=branch,is_active=True,start_at__lt=high,end_at__gt=low,
    )
    if exclude_booking_id:
        occupancy_qs=occupancy_qs.exclude(appointment_id=exclude_booking_id)
    occupancy = list(occupancy_qs.values_list('chair_id','start_at','end_at')) if with_chairs else []
    chair_holds = list(SlotHold.blocking().filter(
        chair__branch=branch,start_at__lt=high,end_at__gt=low,
    ).values_list('chair_id','start_at','end_at')) if with_chairs else []
    def overlaps(intervals, a, b):
        return any(x < b and y > a for x, y in intervals)
    slots = {}
    for row in schedules:
        start = datetime.combine(selected_day, row.start_time)
        limit = datetime.combine(selected_day, row.end_time)
        while start + timedelta(minutes=duration) <= limit:
            end = start + timedelta(minutes=duration)
            aware_start, aware_end = _valid_local_time(start, TZ), _valid_local_time(end, TZ)
            start += timedelta(minutes=15)
            if not aware_start or not aware_end or aware_end - aware_start != timedelta(minutes=duration):
                continue
            if aware_start <= timezone.now():
                continue
            state = 'available'
            if overlaps(absences, aware_start, aware_end) or overlaps(appointments, aware_start, aware_end):
                state = 'blocked'
            elif overlaps(holds, aware_start, aware_end):
                state = 'held'
            choices = []
            if state == 'available' and with_chairs:
                # Precarga las ocupaciones de todo el día para evitar consultar
                # PostgreSQL por cada intervalo y por cada sillón.
                free_chairs = {}
                for assignment in assigned:
                    cid = assignment.chair_id
                    if not _assignment_covers(assignment, aware_start, aware_end):
                        continue
                    blocked_chair = any(
                        taken == cid and x < aware_end and y > aware_start
                        for taken, x, y in (occupancy + chair_holds)
                    )
                    if not blocked_chair:
                        free_chairs[cid] = {'id': str(cid), 'name': assignment.chair.name}
                choices = sorted(free_chairs.values(), key=lambda c: c['name'])
                if not choices:
                    state = 'blocked'
            slots[aware_start.isoformat()] = {
                'start_at': aware_start.isoformat(), 'end_at': aware_end.isoformat(),
                'start_time': aware_start.strftime('%H:%M'), 'end_time': aware_end.strftime('%H:%M'),
                'status': state, 'chairs': choices,
            }
    return [slots[k] for k in sorted(slots)], True


class AvailabilityView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        branch = _branch(request.query_params.get('branch'))
        professional = _professional(request.query_params.get('professional'), branch, request.user)
        day = _date(request.query_params.get('date'), 'date')
        duration = _positive_duration(request.query_params.get('duration', 30))
        own_booking = _original_booking(request.query_params.get('booking'), branch, professional)
        slots, has_schedule = _day_slots(professional, branch, day, duration, own_booking.pk if own_booking else None)
        return Response({'date': day.isoformat(), 'has_schedule': has_schedule,
                         'chairs_enabled': chairs_required(branch), 'slots': slots,
                         'total_slots': sum(s['status'] == 'available' for s in slots)})


class MonthView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        branch = _branch(request.query_params.get('branch'))
        professional = _professional(request.query_params.get('professional'), branch, request.user)
        raw = str(request.query_params.get('month') or '')
        try:
            year, month = map(int, raw.split('-'))
            if not (2020 <= year <= 2100 and 1 <= month <= 12 and raw == f'{year:04d}-{month:02d}'):
                raise ValueError()
        except (TypeError, ValueError) as exc:
            raise ValidationError({'month': 'Use AAAA-MM.'}) from exc
        duration = _positive_duration(request.query_params.get('duration', 30))
        own_booking = _original_booking(request.query_params.get('booking'), branch, professional)
        result = []
        for n in range(1, monthrange(year, month)[1] + 1):
            day = date(year, month, n)
            # Ahorra consultas cuando el profesional no trabaja ese día.
            if not ProfessionalSchedule.objects.filter(
                professional=professional, branch=branch, is_active=True,
                weekday=day.weekday(), valid_from__lte=day,
            ).filter(Q(valid_until__isnull=True) | Q(valid_until__gte=day)).exists():
                state, free = 'off', 0
            else:
                slots, _ = _day_slots(professional, branch, day, duration, own_booking.pk if own_booking else None)
                free = sum(s['status'] == 'available' for s in slots)
                state = 'available' if free else 'blocked'
            result.append({'date': day.isoformat(), 'status': state, 'free_slots': free})
        return Response({'days': result})


class HoldView(APIView):
    permission_classes = [IsAuthenticated]

    @transaction.atomic
    def post(self, request):
        branch = _branch(request.data.get('branch'))
        if not user_can_manage_booking(request.user, branch):
            raise PermissionDenied('No puede tomar reservas en esta sucursal.')
        professional = _professional(request.data.get('professional'), branch, request.user)
        original = _original_booking(request.data.get('booking'), branch, professional)
        start_at = _datetime(request.data.get('start_at'), 'start_at')
        end_at = _datetime(request.data.get('end_at'), 'end_at')
        from apps.bookings.services import _validate_slot
        _validate_slot(professional, branch, start_at, end_at, exclude_id=original.pk if original else None)
        hold = obtain_hold(branch=branch, professional=professional, user=request.user,
                           start_at=start_at, end_at=end_at, chair_id=request.data.get('chair'), booking=original)
        return Response(_serialize_hold(hold), status=status.HTTP_201_CREATED)


class HoldDetailView(APIView):
    permission_classes = [IsAuthenticated]

    @transaction.atomic
    def delete(self, request, pk):
        hold = SlotHold.objects.select_for_update().filter(pk=pk, created_by=request.user).first()
        if hold is None:
            raise NotFound('Bloqueo no encontrado.')
        if hold.consumed_at:
            return Response({'released': False, 'reason': 'La cita ya está confirmada.'})
        if not hold.released_at:
            hold.released_at = timezone.now()
            hold.save(update_fields=['released_at'])
        return Response({'released': True})


class MySchedulesView(APIView):
    """Solo lectura: el odontólogo ve su jornada sin permisos de edición."""
    permission_classes = [IsAuthenticated]

    def get(self, request):
        branch = _branch(request.query_params.get('branch'))
        professional = Professional.objects.filter(user=request.user, is_active=True).first()
        if not professional or not professional_can_work_in_branch(professional, branch):
            raise PermissionDenied('No hay una jornada de su cuenta en esta sucursal.')
        rows = ProfessionalSchedule.objects.filter(professional=professional, branch=branch).order_by('weekday', 'start_time')
        return Response([{
            'id': str(a.pk), 'weekday': a.weekday,
            'start_time': a.start_time.strftime('%H:%M'), 'end_time': a.end_time.strftime('%H:%M'),
            'valid_from': a.valid_from.isoformat(),
            'valid_until': a.valid_until.isoformat() if a.valid_until else None,
            'is_active': a.is_active,
        } for a in rows])

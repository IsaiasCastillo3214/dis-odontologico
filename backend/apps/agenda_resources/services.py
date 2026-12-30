"""Reglas de reserva temporal, elección de sillón y sincronización de ocupación.

TODOS los consumidores de create/reschedule deben entrar desde el servicio de
bookings bajo `select_for_update(Professional)`. La adquisición de un hold también
usa ese mismo cerrojo. PostgreSQL aporta la exclusión final para sillones y citas.
"""
from datetime import date, datetime, timedelta
from uuid import UUID
from zoneinfo import ZoneInfo

from django.conf import settings
from django.db import transaction
from django.db.models import Q
from django.utils import timezone
from rest_framework.exceptions import ValidationError

from apps.appointments.availability import professional_can_work_in_branch
from apps.appointments.models import ProfessionalSchedule
from apps.bookings.models import Appointment

from .models import AppointmentChair, BranchAgendaSettings, ChairAssignment, DentalChair, SlotHold


ACTIVE_BOOKINGS = (
    Appointment.Status.SCHEDULED, Appointment.Status.CONFIRMED,
    Appointment.Status.ARRIVED, Appointment.Status.WAITING,
    Appointment.Status.IN_PROGRESS, Appointment.Status.COMPLETED,
)


def chairs_required(branch):
    return BranchAgendaSettings.objects.filter(branch=branch, use_chairs=True).exists()


def _chair_uuid(value):
    try:
        return UUID(str(value))
    except (ValueError, TypeError, AttributeError) as exc:
        raise ValidationError({'chair': 'Seleccione un sillón válido.'}) from exc


def _assignment_covers(assignment, start_at, end_at):
    local = ZoneInfo(settings.TIME_ZONE)
    start = start_at.astimezone(local)
    end = end_at.astimezone(local)
    day = start.date()
    return (
        day == end.date() and assignment.weekday == day.weekday()
        and assignment.valid_from <= day
        and (assignment.valid_until is None or day <= assignment.valid_until)
        and assignment.start_time <= start.time().replace(tzinfo=None)
        and end.time().replace(tzinfo=None) <= assignment.end_time
    )


def eligible_chairs(professional, branch, start_at, end_at):
    """Sillones habilitados y asignados al odontólogo para todo el intervalo."""
    local_day = start_at.astimezone(ZoneInfo(settings.TIME_ZONE)).date()
    assignments = ChairAssignment.objects.select_related('chair').filter(
        professional=professional, chair__branch=branch, chair__is_active=True,
        is_active=True, weekday=local_day.weekday(), valid_from__lte=local_day,
    ).filter(Q(valid_until__isnull=True) | Q(valid_until__gte=local_day))
    return {a.chair_id: a.chair for a in assignments if _assignment_covers(a, start_at, end_at)}


def chair_is_free(chair, start_at, end_at, *, exclude_appointment_id=None):
    occupied = AppointmentChair.objects.filter(
        chair=chair, is_active=True, start_at__lt=end_at, end_at__gt=start_at,
    )
    if exclude_appointment_id:
        occupied = occupied.exclude(appointment_id=exclude_appointment_id)
    return not occupied.exists()


def active_holds_overlap(professional, start_at, end_at, chair=None, exclude_token=None):
    holds = SlotHold.blocking().filter(start_at__lt=end_at, end_at__gt=start_at)
    if exclude_token:
        holds = holds.exclude(pk=exclude_token)
    criteria = Q(professional=professional)
    if chair:
        criteria |= Q(chair=chair)
    return holds.filter(criteria).exists()


def chair_choices(professional, branch, start_at, end_at, *, exclude_booking_id=None):
    """Disponibilidad real para presentar en el calendario."""
    if not chairs_required(branch):
        return []
    matches = eligible_chairs(professional, branch, start_at, end_at)
    return [
        {'id': str(chair.id), 'name': chair.name}
        for chair in sorted(matches.values(), key=lambda x: x.name)
        if chair_is_free(chair, start_at, end_at, exclude_appointment_id=exclude_booking_id)
        and not SlotHold.blocking().filter(
            chair=chair, start_at__lt=end_at, end_at__gt=start_at,
        ).exists()
    ]


def validate_booking_resources(*, branch, professional, start_at, end_at,
                               user, chair_id=None, hold_token=None, exclude_booking_id=None):
    """Ejecutar dentro de transaction.atomic y con Professional bloqueado.

    La compatibilidad se mantiene: sin sillones se pueden agendar citas sin
    retención previa, pero nunca se puede invadir un hold de otra persona.
    """
    if not professional_can_work_in_branch(professional, branch):
        raise ValidationError({'professional': 'El profesional no está habilitado para esta sucursal.'})
    # Se serializa con cambios del modo de sillones; evita crear reservas sin
    # recurso mientras administración activa la modalidad.
    from apps.organizations.models import Branch
    Branch.objects.select_for_update().get(pk=branch.pk)
    required = chairs_required(branch)
    if required and not chair_id:
        raise ValidationError({'chair': 'Seleccione un sillón asignado al profesional.'})
    if not required and chair_id:
        raise ValidationError({'chair': 'Esta sucursal no utiliza asignación de sillones.'})

    chair = None
    if chair_id:
        # Mismo orden de bloqueos: profesional, luego sillón.
        chair = DentalChair.objects.select_for_update().filter(
            pk=_chair_uuid(chair_id), branch=branch, is_active=True,
        ).first()
        if chair is None:
            raise ValidationError({'chair': 'El sillón no está disponible en esta sucursal.'})
        if chair.pk not in eligible_chairs(professional, branch, start_at, end_at):
            raise ValidationError({'chair': 'El sillón no está asignado al profesional en ese horario.'})
        if not chair_is_free(chair, start_at, end_at, exclude_appointment_id=exclude_booking_id):
            raise ValidationError({'chair': 'El sillón ya está reservado para ese horario.'})

    own_hold = None
    if hold_token:
        try:
            hold_id = UUID(str(hold_token))
        except (ValueError, TypeError, AttributeError) as exc:
            raise ValidationError({'hold_token': 'El bloqueo temporal no es válido.'}) from exc
        own_hold = SlotHold.objects.select_for_update().filter(pk=hold_id, created_by=user).first()
        if not own_hold or own_hold.released_at or own_hold.consumed_at or own_hold.expires_at <= timezone.now():
            raise ValidationError({'hold_token': 'El bloqueo venció. Seleccione nuevamente el horario.'})
        if (own_hold.branch_id != branch.pk or own_hold.professional_id != professional.pk
                or own_hold.chair_id != (chair.pk if chair else None)
                or own_hold.booking_id != exclude_booking_id
                or own_hold.start_at != start_at or own_hold.end_at != end_at):
            raise ValidationError({'hold_token': 'El bloqueo no corresponde a los datos de la cita.'})
    if active_holds_overlap(professional, start_at, end_at, chair=chair,
                            exclude_token=own_hold.pk if own_hold else None):
        raise ValidationError({'start_at': 'El horario está retenido temporalmente por otra persona.'})
    return chair, own_hold


def save_booking_chair(booking, chair):
    """Siempre sincronizar también reprogramaciones y cancelaciones."""
    allocation = AppointmentChair.objects.filter(appointment=booking).first()
    if chair:
        if allocation is None:
            AppointmentChair.objects.create(appointment=booking, chair=chair,
                                            start_at=booking.start_at, end_at=booking.end_at)
        else:
            allocation.chair = chair
            allocation.start_at = booking.start_at
            allocation.end_at = booking.end_at
            allocation.is_active = True
            allocation.save()
    elif allocation is not None:
        allocation.is_active = False
        allocation.save(update_fields=['is_active'])


def deactivate_booking_chair(booking):
    AppointmentChair.objects.filter(appointment=booking, is_active=True).update(is_active=False)


def consume_hold(hold):
    if hold:
        hold.consumed_at = timezone.now()
        hold.save(update_fields=['consumed_at'])


def obtain_hold(*, branch, professional, user, start_at, end_at, chair_id=None, booking=None):
    """Transacción serializable por profesional y sillón frente a create_booking."""
    from apps.bookings.services import _validate_slot
    with transaction.atomic():
        from apps.professionals.models import Professional
        Professional.objects.select_for_update().get(pk=professional.pk)
        _validate_slot(professional, branch, start_at, end_at, exclude_id=booking.pk if booking else None)
        chair, _ = validate_booking_resources(
            branch=branch, professional=professional, start_at=start_at, end_at=end_at,
            user=user, chair_id=chair_id, exclude_booking_id=booking.pk if booking else None,
        )
        return SlotHold.objects.create(
            branch=branch, professional=professional, chair=chair, booking=booking,
            start_at=start_at, end_at=end_at, expires_at=timezone.now()+timedelta(minutes=5),
            created_by=user,
        )

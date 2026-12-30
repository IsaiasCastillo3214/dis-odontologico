from datetime import UTC, datetime, timedelta
from zoneinfo import ZoneInfo

from django.conf import settings
from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import IntegrityError, transaction
from django.utils import timezone
from rest_framework.exceptions import ValidationError

from apps.appointments.availability import (
    ALLOWED_DURATIONS,
    calculate_base_availability,
    professional_can_work_in_branch,
)
from apps.patients.models import PatientBranch
from apps.professionals.models import Professional

from .models import Appointment, AppointmentStatusEvent


ACTIVE_STATUSES = (
    Appointment.Status.SCHEDULED, Appointment.Status.CONFIRMED,
    Appointment.Status.ARRIVED, Appointment.Status.WAITING,
    Appointment.Status.IN_PROGRESS, Appointment.Status.COMPLETED,
)

# Ningún estado terminal puede volver a atenderse ni reactivarse.
FLOW_TRANSITIONS = {
    Appointment.Status.SCHEDULED: {
        Appointment.Status.CONFIRMED, Appointment.Status.ARRIVED,
        Appointment.Status.NO_SHOW, Appointment.Status.CANCELLED,
    },
    Appointment.Status.CONFIRMED: {
        Appointment.Status.ARRIVED, Appointment.Status.NO_SHOW,
        Appointment.Status.CANCELLED,
    },
    Appointment.Status.ARRIVED: {
        Appointment.Status.WAITING, Appointment.Status.IN_PROGRESS,
        Appointment.Status.CANCELLED,
    },
    Appointment.Status.WAITING: {
        Appointment.Status.IN_PROGRESS, Appointment.Status.CANCELLED,
    },
    Appointment.Status.IN_PROGRESS: {Appointment.Status.COMPLETED},
    Appointment.Status.COMPLETED: set(),
    Appointment.Status.NO_SHOW: set(),
    Appointment.Status.CANCELLED: set(),
}


def _validate_scope(patient, professional, branch):
    if not branch.is_active or not branch.organization.is_active:
        raise ValidationError({"branch": "Sucursal no disponible."})
    if not patient.is_active or patient.organization_id != branch.organization_id:
        raise ValidationError({"patient": "Paciente no habilitado en esta clínica."})
    if not PatientBranch.objects.filter(
        patient=patient, branch=branch, is_active=True,
        branch__is_active=True,
    ).exists():
        raise ValidationError({"patient": "El paciente no está asociado a esta sucursal."})
    if not professional_can_work_in_branch(professional, branch):
        raise ValidationError({"professional": "El profesional no atiende en esta sucursal."})


def _validate_slot(professional, branch, start_at, end_at, exclude_id=None):
    if timezone.is_naive(start_at) or timezone.is_naive(end_at):
        raise ValidationError({"start_at": "Incluya zona horaria en ambas fechas."})
    duration = end_at - start_at
    if duration <= timedelta(0) or duration.total_seconds() % 60:
        raise ValidationError({"end_at": "Indique un intervalo válido en minutos completos."})
    minutes = int(duration.total_seconds() // 60)
    if minutes not in ALLOWED_DURATIONS:
        raise ValidationError({"end_at": "Duración permitida: 15, 30, 45, 60, 90 o 120 minutos."})
    if start_at <= timezone.now():
        raise ValidationError({"start_at": "No se puede agendar una cita en el pasado."})

    local_date = start_at.astimezone(ZoneInfo(settings.TIME_ZONE)).date()
    candidates = calculate_base_availability(
        professional=professional, branch=branch, selected_date=local_date,
        duration_minutes=minutes, step_minutes=5, exclude_bookings=True,
    )
    desired = (start_at.astimezone(UTC), end_at.astimezone(UTC))
    matched = False
    for item in candidates:
        candidate = (
            datetime.fromisoformat(item["start_at"]).astimezone(UTC),
            datetime.fromisoformat(item["end_at"]).astimezone(UTC),
        )
        if candidate == desired:
            matched = True
            break
    if not matched:
        raise ValidationError({
            "start_at": "La hora no coincide con un horario disponible o tiene un bloqueo."
        })

    occupied = Appointment.objects.filter(
        professional=professional,
        start_at__lt=end_at,
        end_at__gt=start_at,
        status__in=ACTIVE_STATUSES,
    )
    if exclude_id is not None:
        occupied = occupied.exclude(pk=exclude_id)
    if occupied.exists():
        raise ValidationError({
            "start_at": "El profesional ya tiene una cita en ese horario."
        })


def _save_with_validation(booking):
    try:
        booking.full_clean()
        booking.save()
    except DjangoValidationError as exc:
        raise ValidationError(
            exc.message_dict if hasattr(exc, "message_dict") else exc.messages
        ) from exc


def _conflict_to_api_error(exc):
    raise ValidationError({
        "start_at": "El profesional o el sillón ya tiene una reserva en ese horario. Actualice la disponibilidad."
    }) from exc


def create_booking(*, patient, professional, branch, start_at, end_at, created_by,
                   administrative_note="", chair_id=None, hold_token=None):
    try:
        with transaction.atomic():
            Professional.objects.select_for_update().get(pk=professional.pk)
            _validate_scope(patient, professional, branch)
            _validate_slot(professional, branch, start_at, end_at)
            from apps.agenda_resources.services import (
                validate_booking_resources, save_booking_chair, consume_hold,
            )
            chair, selected_hold = validate_booking_resources(
                branch=branch, professional=professional, start_at=start_at, end_at=end_at,
                user=created_by, chair_id=chair_id, hold_token=hold_token,
            )
            booking = Appointment(
                patient=patient, professional=professional, branch=branch,
                start_at=start_at, end_at=end_at, created_by=created_by,
                administrative_note=administrative_note,
            )
            _save_with_validation(booking)
            save_booking_chair(booking, chair)
            consume_hold(selected_hold)
            AppointmentStatusEvent.objects.create(
                appointment=booking, from_status="", to_status=booking.status,
                changed_by=created_by,
            )
            return booking
    except IntegrityError as exc:
        _conflict_to_api_error(exc)


def reschedule_booking(*, booking, start_at, end_at, administrative_note=None,
                       user=None, chair_id=None, hold_token=None):
    try:
        with transaction.atomic():
            Professional.objects.select_for_update().get(pk=booking.professional_id)
            booking = Appointment.objects.select_for_update().select_related(
                "patient", "professional", "professional__user", "branch", "branch__organization"
            ).get(pk=booking.pk)
            if booking.status not in (Appointment.Status.SCHEDULED, Appointment.Status.CONFIRMED):
                raise ValidationError({"status": "Solo se reprograman citas agendadas o confirmadas."})
            _validate_scope(booking.patient, booking.professional, booking.branch)
            _validate_slot(
                booking.professional, booking.branch, start_at, end_at,
                exclude_id=booking.pk,
            )
            from apps.agenda_resources.models import AppointmentChair
            from apps.agenda_resources.services import (
                validate_booking_resources, save_booking_chair, consume_hold,
            )
            allocation = AppointmentChair.objects.filter(appointment=booking, is_active=True).first()
            chosen_chair = chair_id if chair_id is not None else (str(allocation.chair_id) if allocation else None)
            chair, selected_hold = validate_booking_resources(
                branch=booking.branch, professional=booking.professional,
                start_at=start_at, end_at=end_at, user=user or booking.created_by,
                chair_id=chosen_chair, hold_token=hold_token,
                exclude_booking_id=booking.pk,
            )
            booking.start_at = start_at
            booking.end_at = end_at
            if administrative_note is not None:
                booking.administrative_note = administrative_note
            _save_with_validation(booking)
            save_booking_chair(booking, chair)
            consume_hold(selected_hold)
            return booking
    except IntegrityError as exc:
        _conflict_to_api_error(exc)


def change_booking_status(*, booking, target, changed_by, cancellation_reason="", note=""):
    """Transición atómica y auditada; impide dobles escrituras y saltos inválidos."""
    with transaction.atomic():
        # Bloqueo uniforme: mismo orden para altas, reprogramaciones y cambios de estado.
        Professional.objects.select_for_update().get(pk=booking.professional_id)
        booking = Appointment.objects.select_for_update().select_related(
            "professional", "branch", "branch__organization"
        ).get(pk=booking.pk)
        previous = booking.status
        if target not in FLOW_TRANSITIONS.get(previous, set()):
            raise ValidationError({"status": "No es posible realizar ese cambio desde el estado actual."})

        now = timezone.now()
        operational = {
            Appointment.Status.ARRIVED: "arrived_at",
            Appointment.Status.WAITING: "waiting_at",
            Appointment.Status.IN_PROGRESS: "started_at",
            Appointment.Status.COMPLETED: "completed_at",
            Appointment.Status.NO_SHOW: "no_show_at",
        }
        if target in operational:
            today = now.astimezone(ZoneInfo(settings.TIME_ZONE)).date()
            booking_day = booking.start_at.astimezone(ZoneInfo(settings.TIME_ZONE)).date()
            if today < booking_day:
                raise ValidationError({"status": "No se puede registrar la atención antes del día de la cita."})
            if target == Appointment.Status.NO_SHOW and now < booking.start_at:
                raise ValidationError({"status": "Solo se marca inasistencia desde la hora de la cita."})
            setattr(booking, operational[target], now)

        booking.status = target
        if target == Appointment.Status.CANCELLED:
            booking.cancellation_reason = cancellation_reason.strip()
        _save_with_validation(booking)
        if target in (Appointment.Status.CANCELLED, Appointment.Status.NO_SHOW):
            from apps.agenda_resources.services import deactivate_booking_chair
            deactivate_booking_chair(booking)
        AppointmentStatusEvent.objects.create(
            appointment=booking, from_status=previous, to_status=target,
            changed_by=changed_by, note=note.strip(),
        )
        return booking

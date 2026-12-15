from datetime import UTC, datetime, time, timedelta
from zoneinfo import ZoneInfo

from django.conf import settings
from django.db.models import Q

from apps.accounts.models import Membership

from .models import (
    ProfessionalSchedule,
    ProfessionalUnavailability,
)


ALLOWED_DURATIONS = (15, 30, 45, 60, 90, 120)
ALLOWED_STEPS = (5, 10, 15, 30)


def professional_can_work_in_branch(professional, branch):
    """Comprueba la habilitación del profesional en la sucursal."""
    if (
        not professional.is_active
        or not professional.user.is_active
        or not branch.is_active
        or not branch.organization.is_active
    ):
        return False

    memberships = (
        Membership.objects.filter(
            user_id=professional.user_id,
            organization_id=branch.organization_id,
            is_active=True,
            roles__code="DENTIST",
            roles__is_active=True,
        ).distinct()
    )
    for membership in memberships:
        if membership.all_branches_access:
            return True
        if membership.branches.filter(
            pk=branch.pk, is_active=True,
        ).exists():
            return True
    return False


def _valid_local_time(naive_datetime, local_timezone):
    """Omite horas ambiguas o inexistentes por cambio horario."""
    aware = naive_datetime.replace(
        tzinfo=local_timezone,
        fold=0,
    )
    alternate = naive_datetime.replace(
        tzinfo=local_timezone,
        fold=1,
    )
    if aware.utcoffset() != alternate.utcoffset():
        return None

    roundtrip = (
        aware.astimezone(UTC)
        .astimezone(local_timezone)
    )
    if roundtrip.replace(tzinfo=None) != naive_datetime:
        return None
    return aware


def calculate_base_availability(
    *,
    professional,
    branch,
    selected_date,
    duration_minutes,
    step_minutes,
    exclude_bookings=False,
):
    """
    Genera los intervalos disponibles:
    horarios - ausencias - reservas activas.

    exclude_bookings=True es exclusivo del servicio de escritura,
    que aplica su propia exclusión PostgreSQL dentro de transacción.
    """
    local_timezone = ZoneInfo(settings.TIME_ZONE)
    duration = timedelta(minutes=duration_minutes)
    step = timedelta(minutes=step_minutes)

    schedules = (
        ProfessionalSchedule.objects.filter(
            professional=professional,
            branch=branch,
            is_active=True,
            weekday=selected_date.weekday(),
            valid_from__lte=selected_date,
        ).filter(
            Q(valid_until__isnull=True)
            | Q(valid_until__gte=selected_date)
        ).order_by("start_time", "end_time")
    )

    search_from = datetime.combine(
        selected_date - timedelta(days=1),
        time.min,
        tzinfo=local_timezone,
    ).astimezone(UTC)
    search_until = datetime.combine(
        selected_date + timedelta(days=2),
        time.min,
        tzinfo=local_timezone,
    ).astimezone(UTC)

    unavailabilities = list(
        ProfessionalUnavailability.objects.filter(
            professional=professional,
            organization_id=branch.organization_id,
            is_active=True,
            start_at__lt=search_until,
            end_at__gt=search_from,
        ).filter(
            Q(branch__isnull=True)
            | Q(branch=branch)
        )
    )
    blocked_intervals = [
        (block.start_at.astimezone(UTC), block.end_at.astimezone(UTC))
        for block in unavailabilities
    ]

    if not exclude_bookings:
        # La exclusión es global por profesional: una cita en otra
        # sucursal o clínica también ocupa su tiempo.
        from apps.bookings.models import Appointment

        bookings = Appointment.objects.filter(
            professional=professional,
            status__in=(
                Appointment.Status.SCHEDULED,
                Appointment.Status.CONFIRMED,
                Appointment.Status.ARRIVED,
                Appointment.Status.WAITING,
                Appointment.Status.IN_PROGRESS,
                Appointment.Status.COMPLETED,
            ),
            start_at__lt=search_until,
            end_at__gt=search_from,
        )
        blocked_intervals.extend(
            (
                booking.start_at.astimezone(UTC),
                booking.end_at.astimezone(UTC),
            )
            for booking in bookings
        )

    found_slots = {}

    for schedule in schedules:
        current = datetime.combine(
            selected_date,
            schedule.start_time,
        )
        schedule_end = datetime.combine(
            selected_date,
            schedule.end_time,
        )
        while current + duration <= schedule_end:
            end = current + duration

            start_at = _valid_local_time(current, local_timezone)
            end_at = _valid_local_time(end, local_timezone)

            if start_at is not None and end_at is not None:
                start_utc = start_at.astimezone(UTC)
                end_utc = end_at.astimezone(UTC)
                correct_duration = (
                    end_utc - start_utc == duration
                )
                overlaps = any(
                    start_utc < blocked_end and end_utc > blocked_start
                    for blocked_start, blocked_end in blocked_intervals
                )
                if correct_duration and not overlaps:
                    found_slots[(start_utc, end_utc)] = {
                        "start_at": start_at.isoformat(timespec="seconds"),
                        "end_at": end_at.isoformat(timespec="seconds"),
                        "start_time": current.strftime("%H:%M"),
                        "end_time": end.strftime("%H:%M"),
                    }

            current += step

    return [slot for _, slot in sorted(found_slots.items())]

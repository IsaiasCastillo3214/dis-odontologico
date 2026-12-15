import uuid

from django.contrib.postgres.constraints import ExclusionConstraint
from django.contrib.postgres.fields import DateTimeRangeField, RangeBoundary, RangeOperators
from django.core.exceptions import ValidationError
from django.db import models
from django.db.models import F, Func, Q
from django.utils import timezone

from apps.core.models import UUIDTimeStampedModel
from apps.organizations.models import Branch
from apps.patients.models import Patient, PatientBranch
from apps.professionals.models import Professional


class TsTzRange(Func):
    """Intervalo PostgreSQL [inicio, fin): permite citas consecutivas."""
    function = "TSTZRANGE"
    output_field = DateTimeRangeField()


class Appointment(UUIDTimeStampedModel):
    class Status(models.TextChoices):
        SCHEDULED = "SCHEDULED", "Agendada"
        CONFIRMED = "CONFIRMED", "Confirmada"
        CANCELLED = "CANCELLED", "Cancelada"
        ARRIVED = "ARRIVED", "Llegó a recepción"
        WAITING = "WAITING", "En sala de espera"
        IN_PROGRESS = "IN_PROGRESS", "En atención"
        COMPLETED = "COMPLETED", "Finalizada"
        NO_SHOW = "NO_SHOW", "Inasistencia"

    branch = models.ForeignKey(
        Branch, on_delete=models.PROTECT, related_name="bookings",
        verbose_name="Sucursal",
    )
    professional = models.ForeignKey(
        Professional, on_delete=models.PROTECT, related_name="bookings",
        verbose_name="Profesional",
    )
    patient = models.ForeignKey(
        Patient, on_delete=models.PROTECT, related_name="bookings",
        verbose_name="Paciente",
    )
    start_at = models.DateTimeField(verbose_name="Inicio")
    end_at = models.DateTimeField(verbose_name="Término")
    status = models.CharField(
        max_length=12, choices=Status.choices, default=Status.SCHEDULED,
        verbose_name="Estado",
    )
    administrative_note = models.CharField(
        max_length=250, blank=True, verbose_name="Nota administrativa",
        help_text="No registrar antecedentes ni diagnósticos clínicos.",
    )
    cancellation_reason = models.CharField(
        max_length=250, blank=True, verbose_name="Motivo de cancelación",
    )
    arrived_at = models.DateTimeField(null=True, blank=True, verbose_name="Llegada")
    waiting_at = models.DateTimeField(null=True, blank=True, verbose_name="Ingreso a espera")
    started_at = models.DateTimeField(null=True, blank=True, verbose_name="Inicio de atención")
    completed_at = models.DateTimeField(null=True, blank=True, verbose_name="Fin de atención")
    no_show_at = models.DateTimeField(null=True, blank=True, verbose_name="Registro de inasistencia")
    created_by = models.ForeignKey(
        "accounts.User", on_delete=models.PROTECT,
        related_name="bookings_created", verbose_name="Creada por",
    )

    class Meta:
        verbose_name = "Reserva odontológica"
        verbose_name_plural = "Reservas odontológicas"
        ordering = ["start_at", "id"]
        indexes = [
            models.Index(fields=["branch", "start_at"]),
            models.Index(fields=["professional", "start_at"]),
            models.Index(fields=["patient", "start_at"]),
        ]
        constraints = [
            models.CheckConstraint(
                condition=Q(end_at__gt=F("start_at")),
                name="booking_end_after_start",
            ),
            ExclusionConstraint(
                name="booking_no_professional_overlap",
                expressions=[
                    ("professional", RangeOperators.EQUAL),
                    (
                        TsTzRange("start_at", "end_at", RangeBoundary()),
                        RangeOperators.OVERLAPS,
                    ),
                ],
                condition=Q(status__in=[
                    "SCHEDULED", "CONFIRMED", "ARRIVED", "WAITING", "IN_PROGRESS", "COMPLETED"
                ]),
            ),
        ]

    def clean(self):
        super().clean()
        errors = {}
        if self.start_at and timezone.is_naive(self.start_at):
            errors["start_at"] = "Se requiere fecha y hora con zona horaria."
        if self.end_at and timezone.is_naive(self.end_at):
            errors["end_at"] = "Se requiere fecha y hora con zona horaria."
        if self.start_at and self.end_at:
            if timezone.is_aware(self.start_at) and timezone.is_aware(self.end_at):
                if self.end_at <= self.start_at:
                    errors["end_at"] = "El término debe ser posterior al inicio."
        if self.branch_id and self.patient_id:
            if self.patient.organization_id != self.branch.organization_id:
                errors["patient"] = "El paciente pertenece a otra clínica."
            elif self.status != self.Status.CANCELLED and not PatientBranch.objects.filter(
                patient_id=self.patient_id, branch_id=self.branch_id, is_active=True,
                branch__is_active=True,
            ).exists():
                errors["patient"] = "El paciente no está habilitado en esta sucursal."
        if errors:
            raise ValidationError(errors)

    def __str__(self):
        return f"{self.patient.full_name} — {self.start_at:%d-%m-%Y %H:%M} — {self.get_status_display()}"


class AppointmentStatusEvent(models.Model):
    """Bitácora inmutable de transiciones administrativas; no guarda diagnósticos."""
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    appointment = models.ForeignKey(
        Appointment, on_delete=models.PROTECT, related_name="status_events",
    )
    from_status = models.CharField(max_length=12, blank=True)
    to_status = models.CharField(max_length=12, choices=Appointment.Status.choices)
    changed_by = models.ForeignKey(
        "accounts.User", on_delete=models.PROTECT, related_name="booking_status_events",
    )
    note = models.CharField(max_length=250, blank=True)
    created_at = models.DateTimeField(default=timezone.now, editable=False)

    class Meta:
        ordering = ["created_at", "id"]
        indexes = [models.Index(fields=["appointment", "created_at"])]
        verbose_name = "Cambio de estado de cita"
        verbose_name_plural = "Historiales de estado de citas"

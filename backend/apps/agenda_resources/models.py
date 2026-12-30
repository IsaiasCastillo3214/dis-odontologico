"""Sillones opcionales y retenciones temporales para evitar dobles reservas.

Los intervalos [inicio, término) permiten citas consecutivas. La restricción de
exclusión de ocupación es el último resguardo de concurrencia en PostgreSQL.
"""
import uuid

from django.conf import settings
from django.contrib.postgres.constraints import ExclusionConstraint
from django.contrib.postgres.fields import RangeBoundary, RangeOperators
from django.core.exceptions import ValidationError
from django.db import models
from django.db.models import F, Q
from django.utils import timezone

from apps.bookings.models import TsTzRange


class BranchAgendaSettings(models.Model):
    branch = models.OneToOneField("organizations.Branch", on_delete=models.PROTECT, related_name="dental_chair_settings")
    use_chairs = models.BooleanField(default=False)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        verbose_name = "Configuración de recursos por sucursal"


class DentalChair(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    branch = models.ForeignKey("organizations.Branch", on_delete=models.PROTECT, related_name="dental_chairs")
    name = models.CharField(max_length=60)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ("name",)
        constraints = [models.UniqueConstraint(fields=["branch", "name"], name="dental_chair_name_per_branch")]

    def __str__(self):
        return f"{self.branch.name} · {self.name}"


class ChairAssignment(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    chair = models.ForeignKey(DentalChair, on_delete=models.PROTECT, related_name="assignments")
    professional = models.ForeignKey("professionals.Professional", on_delete=models.PROTECT, related_name="chair_assignments")
    weekday = models.PositiveSmallIntegerField()  # lunes=0
    start_time = models.TimeField()
    end_time = models.TimeField()
    valid_from = models.DateField()
    valid_until = models.DateField(null=True, blank=True)
    is_active = models.BooleanField(default=True)

    class Meta:
        ordering = ("weekday", "start_time", "chair__name")
        constraints = [
            models.CheckConstraint(condition=Q(weekday__gte=0, weekday__lte=6), name="chair_assignment_weekday_range"),
            models.CheckConstraint(condition=Q(end_time__gt=F("start_time")), name="chair_assignment_positive_period"),
        ]

    def clean(self):
        if self.valid_until and self.valid_until < self.valid_from:
            raise ValidationError({"valid_until": "La vigencia termina antes de su inicio."})


class AppointmentChair(models.Model):
    """Ocupación asociada a la cita. El intervalo está duplicado por exigencia
    de exclusión PostgreSQL, y se sincroniza en los servicios de reservas.
    """
    appointment = models.OneToOneField("bookings.Appointment", on_delete=models.PROTECT, related_name="chair_allocation")
    chair = models.ForeignKey(DentalChair, on_delete=models.PROTECT, related_name="reservations")
    start_at = models.DateTimeField()
    end_at = models.DateTimeField()
    is_active = models.BooleanField(default=True)

    class Meta:
        constraints = [
            models.CheckConstraint(condition=Q(end_at__gt=F("start_at")), name="chair_reservation_positive_period"),
            ExclusionConstraint(
                name="chair_reservation_no_overlap",
                expressions=[
                    ("chair", RangeOperators.EQUAL),
                    (TsTzRange("start_at", "end_at", RangeBoundary()), RangeOperators.OVERLAPS),
                ],
                condition=Q(is_active=True),
            ),
        ]


class SlotHold(models.Model):
    """Bloqueo efímero. Los vencidos no bloquean incluso si no se depuran."""
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    branch = models.ForeignKey("organizations.Branch", on_delete=models.PROTECT)
    professional = models.ForeignKey("professionals.Professional", on_delete=models.PROTECT)
    booking = models.ForeignKey("bookings.Appointment", on_delete=models.PROTECT, null=True, blank=True)
    chair = models.ForeignKey(DentalChair, on_delete=models.PROTECT, null=True, blank=True)
    start_at = models.DateTimeField()
    end_at = models.DateTimeField()
    expires_at = models.DateTimeField()
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT)
    created_at = models.DateTimeField(default=timezone.now)
    released_at = models.DateTimeField(null=True, blank=True)
    consumed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        indexes = [
            models.Index(fields=["professional", "expires_at"]),
            models.Index(fields=["chair", "expires_at"]),
        ]
        constraints = [models.CheckConstraint(condition=Q(end_at__gt=F("start_at")), name="hold_positive_period")]

    @classmethod
    def blocking(cls, now=None):
        now = now or timezone.now()
        return cls.objects.filter(expires_at__gt=now, released_at__isnull=True, consumed_at__isnull=True)

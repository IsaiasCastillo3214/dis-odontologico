from django.core.exceptions import ValidationError
from django.db import models, transaction
from django.db.models import F, Q
from django.utils import timezone

from apps.accounts.models import Membership
from apps.core.models import UUIDTimeStampedModel
from apps.organizations.models import Branch, Organization
from apps.professionals.models import Professional


class ProfessionalSchedule(UUIDTimeStampedModel):
    """
    Horario regular de atención de un profesional
    en una sucursal.
    """

    class Weekday(models.IntegerChoices):
        MONDAY = 0, "Lunes"
        TUESDAY = 1, "Martes"
        WEDNESDAY = 2, "Miércoles"
        THURSDAY = 3, "Jueves"
        FRIDAY = 4, "Viernes"
        SATURDAY = 5, "Sábado"
        SUNDAY = 6, "Domingo"

    professional = models.ForeignKey(
        Professional,
        on_delete=models.PROTECT,
        related_name="schedules",
        verbose_name="Profesional",
    )

    branch = models.ForeignKey(
        Branch,
        on_delete=models.PROTECT,
        related_name="professional_schedules",
        verbose_name="Sucursal",
    )

    weekday = models.PositiveSmallIntegerField(
        choices=Weekday.choices,
        verbose_name="Día de la semana",
    )

    start_time = models.TimeField(
        verbose_name="Hora de inicio",
    )

    end_time = models.TimeField(
        verbose_name="Hora de término",
    )

    valid_from = models.DateField(
        verbose_name="Vigente desde",
    )

    valid_until = models.DateField(
        null=True,
        blank=True,
        verbose_name="Vigente hasta",
    )

    is_active = models.BooleanField(
        default=True,
        verbose_name="Activo",
    )

    class Meta:
        ordering = [
            "branch__name",
            "professional__user__last_name",
            "weekday",
            "start_time",
        ]

        verbose_name = "Horario profesional"
        verbose_name_plural = "Horarios profesionales"

        indexes = [
            models.Index(
                fields=[
                    "professional",
                    "branch",
                    "weekday",
                    "is_active",
                ],
            ),
        ]

        constraints = [
            models.CheckConstraint(
                condition=Q(
                    end_time__gt=F("start_time")
                ),
                name="schedule_end_time_after_start_time",
            ),
            models.CheckConstraint(
                condition=(
                    Q(valid_until__isnull=True)
                    | Q(
                        valid_until__gte=F("valid_from")
                    )
                ),
                name="schedule_valid_until_after_valid_from",
            ),
        ]

    def clean(self):
        super().clean()

        errors = {}

        if (
            self.start_time
            and self.end_time
            and self.end_time <= self.start_time
        ):
            errors["end_time"] = (
                "La hora de término debe ser posterior "
                "a la hora de inicio."
            )

        if (
            self.valid_until
            and self.valid_from
            and self.valid_until < self.valid_from
        ):
            errors["valid_until"] = (
                "La fecha de término no puede ser "
                "anterior a la fecha de inicio."
            )

        if self.professional_id and self.branch_id:
            if not self._professional_can_work_in_branch():
                errors["branch"] = (
                    "El profesional no tiene una membresía "
                    "activa con rol de odontólogo y acceso "
                    "a esta sucursal."
                )

        if (
            self.professional_id
            and self.branch_id
            and self.weekday is not None
            and self.start_time
            and self.end_time
            and self.valid_from
            and self.is_active
        ):
            if self._has_overlapping_schedule():
                errors["start_time"] = (
                    "El horario se superpone con otro "
                    "bloque activo del profesional."
                )

        if errors:
            raise ValidationError(errors)

    def _professional_can_work_in_branch(self):
        memberships = (
            Membership.objects
            .filter(
                user=self.professional.user,
                organization=self.branch.organization,
                organization__is_active=True,
                is_active=True,
                roles__code="DENTIST",
                roles__is_active=True,
            )
            .distinct()
        )

        for membership in memberships:
            if membership.all_branches_access:
                return True

            if membership.branches.filter(
                pk=self.branch_id,
                is_active=True,
            ).exists():
                return True

        return False

    def _has_overlapping_schedule(self):
        queryset = ProfessionalSchedule.objects.filter(
            professional=self.professional,
            branch=self.branch,
            weekday=self.weekday,
            is_active=True,
            start_time__lt=self.end_time,
            end_time__gt=self.start_time,
        )

        if self.pk:
            queryset = queryset.exclude(pk=self.pk)

        for schedule in queryset:
            existing_end = schedule.valid_until
            new_end = self.valid_until

            existing_starts_before_new_ends = (
                new_end is None
                or schedule.valid_from <= new_end
            )

            new_starts_before_existing_ends = (
                existing_end is None
                or self.valid_from <= existing_end
            )

            if (
                existing_starts_before_new_ends
                and new_starts_before_existing_ends
            ):
                return True

        return False

    def save(self, *args, **kwargs):
        self.full_clean()
        return super().save(*args, **kwargs)

    def __str__(self):
        return (
            f"{self.professional.full_name} - "
            f"{self.branch.name} - "
            f"{self.get_weekday_display()} "
            f"{self.start_time:%H:%M}-"
            f"{self.end_time:%H:%M}"
        )


class ProfessionalUnavailability(UUIDTimeStampedModel):
    """
    Bloqueo o ausencia de un profesional.

    branch=None:
        afecta todas las sucursales de la organización.

    branch con valor:
        afecta solamente esa sucursal.

    No afecta automáticamente a otras organizaciones
    donde trabaje el mismo profesional.
    """

    class Reason(models.TextChoices):
        BLOCK = "BLOCK", "Bloqueo de agenda"
        VACATION = "VACATION", "Vacaciones"
        MEDICAL_LEAVE = "MEDICAL_LEAVE", "Licencia médica"
        TRAINING = "TRAINING", "Capacitación"
        PERSONAL_LEAVE = "PERSONAL_LEAVE", "Permiso"
        OTHER = "OTHER", "Otro"

    professional = models.ForeignKey(
        Professional,
        on_delete=models.PROTECT,
        related_name="unavailabilities",
        verbose_name="Profesional",
    )

    organization = models.ForeignKey(
        Organization,
        on_delete=models.PROTECT,
        related_name="professional_unavailabilities",
        verbose_name="Organización",
    )

    branch = models.ForeignKey(
        Branch,
        on_delete=models.PROTECT,
        related_name="professional_unavailabilities",
        null=True,
        blank=True,
        verbose_name="Sucursal",
        help_text=(
            "Déjelo vacío para bloquear todas las "
            "sucursales de esta organización."
        ),
    )

    start_at = models.DateTimeField(
        verbose_name="Inicio del bloqueo",
    )

    end_at = models.DateTimeField(
        verbose_name="Término del bloqueo",
    )

    reason = models.CharField(
        max_length=30,
        choices=Reason.choices,
        default=Reason.BLOCK,
        verbose_name="Motivo",
    )

    notes = models.TextField(
        blank=True,
        verbose_name="Observación interna",
        help_text=(
            "No incluya diagnósticos ni detalles "
            "médicos sensibles."
        ),
    )

    is_active = models.BooleanField(
        default=True,
        verbose_name="Activo",
    )

    class Meta:
        ordering = [
            "start_at",
            "professional__user__last_name",
        ]

        verbose_name = "Bloqueo o ausencia"
        verbose_name_plural = "Bloqueos y ausencias"

        indexes = [
            models.Index(
                fields=[
                    "professional",
                    "organization",
                    "start_at",
                ],
            ),
            models.Index(
                fields=[
                    "organization",
                    "branch",
                    "is_active",
                ],
            ),
        ]

        constraints = [
            models.CheckConstraint(
                condition=Q(
                    end_at__gt=F("start_at")
                ),
                name="unavailability_end_after_start",
            ),
        ]

    def clean(self):
        super().clean()

        errors = {}

        if self.start_at and timezone.is_naive(self.start_at):
            errors["start_at"] = (
                "Debe indicar una fecha y hora con "
                "zona horaria."
            )

        if self.end_at and timezone.is_naive(self.end_at):
            errors["end_at"] = (
                "Debe indicar una fecha y hora con "
                "zona horaria."
            )

        dates_valid = (
            self.start_at
            and self.end_at
            and timezone.is_aware(self.start_at)
            and timezone.is_aware(self.end_at)
        )

        if dates_valid and self.end_at <= self.start_at:
            errors["end_at"] = (
                "El término debe ser posterior al inicio."
            )
            dates_valid = False

        if self.branch_id and self.organization_id:
            if self.branch.organization_id != self.organization_id:
                errors["branch"] = (
                    "La sucursal no pertenece a "
                    "la organización seleccionada."
                )

        if self.is_active:
            if self.organization_id and not self.organization.is_active:
                errors["organization"] = (
                    "La organización se encuentra inactiva."
                )

            if self.professional_id and not self.professional.is_active:
                errors["professional"] = (
                    "El profesional se encuentra inactivo."
                )

            if self.branch_id and not self.branch.is_active:
                errors["branch"] = (
                    "La sucursal se encuentra inactiva."
                )

            if (
                self.professional_id
                and self.organization_id
                and "branch" not in errors
                and "organization" not in errors
                and not self._professional_has_access()
            ):
                errors["professional"] = (
                    "El profesional necesita una membresía "
                    "activa con rol DENTIST y acceso "
                    "al ámbito seleccionado."
                )

            if (
                dates_valid
                and self.professional_id
                and self.organization_id
                and "professional" not in errors
                and "organization" not in errors
                and "branch" not in errors
                and self._has_overlap()
            ):
                errors["start_at"] = (
                    "Ya existe un bloqueo activo superpuesto "
                    "para este profesional."
                )

        if errors:
            raise ValidationError(errors)

    def _professional_has_access(self):
        memberships = (
            Membership.objects
            .filter(
                user_id=self.professional.user_id,
                organization_id=self.organization_id,
                organization__is_active=True,
                is_active=True,
                roles__code="DENTIST",
                roles__is_active=True,
            )
            .distinct()
        )

        if not self.branch_id:
            return memberships.exists()

        for membership in memberships:
            if membership.all_branches_access:
                return True

            if membership.branches.filter(
                pk=self.branch_id,
                is_active=True,
            ).exists():
                return True

        return False

    def _has_overlap(self):
        queryset = ProfessionalUnavailability.objects.filter(
            professional_id=self.professional_id,
            organization_id=self.organization_id,
            is_active=True,
            start_at__lt=self.end_at,
            end_at__gt=self.start_at,
        )

        if self.pk:
            queryset = queryset.exclude(pk=self.pk)

        if self.branch_id:
            queryset = queryset.filter(
                Q(branch_id=self.branch_id)
                | Q(branch__isnull=True)
            )

        # Si branch es None, el bloqueo es organizacional
        # y se compara contra todas las sucursales.
        return queryset.exists()

    def save(self, *args, **kwargs):
        # Serializa las escrituras por profesional para que
        # dos solicitudes concurrentes no validen la misma
        # franja de tiempo simultáneamente.
        with transaction.atomic():
            if self.professional_id:
                Professional.objects.select_for_update().get(
                    pk=self.professional_id
                )

            self.full_clean()
            return super().save(*args, **kwargs)

    def __str__(self):
        scope = (
            self.branch.name
            if self.branch_id
            else f"Toda {self.organization.name}"
        )

        return (
            f"{self.professional.full_name} - "
            f"{scope} - "
            f"{self.start_at:%d-%m-%Y %H:%M}"
        )
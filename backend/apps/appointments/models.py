from django.core.exceptions import ValidationError
from django.db import models
from django.db.models import F, Q

from apps.accounts.models import Membership
from apps.core.models import UUIDTimeStampedModel
from apps.organizations.models import Branch
from apps.professionals.models import Professional


class ProfessionalSchedule(UUIDTimeStampedModel):
    """
    Horario regular de atención de un profesional
    en una sucursal determinada.

    Un profesional puede tener varios bloques
    durante el mismo día, siempre que no se superpongan.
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
        help_text=(
            "Déjelo vacío si el horario no tiene "
            "una fecha de término definida."
        ),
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
                        valid_until__gte=F(
                            "valid_from"
                        )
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

        if (
            self.professional_id
            and self.branch_id
        ):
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
        """
        Comprueba que el usuario asociado al profesional
        tenga una membresía activa con rol DENTIST en la
        organización y acceso a la sucursal.
        """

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
        """
        Detecta superposición de horario considerando:
        - profesional;
        - sucursal;
        - día;
        - horas;
        - período de vigencia.
        """

        queryset = ProfessionalSchedule.objects.filter(
            professional=self.professional,
            branch=self.branch,
            weekday=self.weekday,
            is_active=True,
            start_time__lt=self.end_time,
            end_time__gt=self.start_time,
        )

        if self.pk:
            queryset = queryset.exclude(
                pk=self.pk
            )

        for schedule in queryset:
            existing_end = (
                schedule.valid_until
            )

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

        super().save(
            *args,
            **kwargs,
        )

    def __str__(self):
        return (
            f"{self.professional.full_name} - "
            f"{self.branch.name} - "
            f"{self.get_weekday_display()} "
            f"{self.start_time:%H:%M}-"
            f"{self.end_time:%H:%M}"
        )
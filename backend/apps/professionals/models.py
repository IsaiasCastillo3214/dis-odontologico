from django.conf import settings
from django.db import models

from apps.core.models import UUIDTimeStampedModel
from apps.core.validators import (
    normalize_chilean_rut,
    validate_chilean_rut,
)


class Specialty(UUIDTimeStampedModel):
    """
    Especialidad clínica que puede asociarse
    a uno o más profesionales.
    """

    code = models.CharField(
        max_length=50,
        unique=True,
        verbose_name="Código",
    )

    name = models.CharField(
        max_length=150,
        unique=True,
        verbose_name="Nombre",
    )

    description = models.TextField(
        blank=True,
        verbose_name="Descripción",
    )

    is_active = models.BooleanField(
        default=True,
        verbose_name="Activo",
    )

    class Meta:
        ordering = ["name"]
        verbose_name = "Especialidad"
        verbose_name_plural = "Especialidades"

    def save(self, *args, **kwargs):
        if self.code:
            self.code = self.code.strip().upper()

        super().save(*args, **kwargs)

    def __str__(self):
        return self.name


class Professional(UUIDTimeStampedModel):
    """
    Perfil profesional asociado a un usuario del DIS.

    User mantiene la identidad y autenticación.
    Professional contiene exclusivamente información
    relacionada con su condición profesional.
    """

    user = models.OneToOneField(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="professional_profile",
        verbose_name="Usuario",
    )

    rut = models.CharField(
        max_length=12,
        unique=True,
        validators=[
            validate_chilean_rut,
        ],
        verbose_name="RUT",
    )

    profession = models.CharField(
        max_length=150,
        default="Cirujano dentista",
        verbose_name="Profesión",
    )

    registration_number = models.CharField(
        max_length=100,
        blank=True,
        verbose_name="N.º de registro profesional",
    )

    specialties = models.ManyToManyField(
        Specialty,
        related_name="professionals",
        blank=True,
        verbose_name="Especialidades",
    )

    is_active = models.BooleanField(
        default=True,
        verbose_name="Activo",
    )

    class Meta:
        ordering = [
            "user__last_name",
            "user__first_name",
        ]

        verbose_name = "Profesional"
        verbose_name_plural = "Profesionales"

        indexes = [
            models.Index(
                fields=["rut"],
            ),
            models.Index(
                fields=["is_active"],
            ),
        ]

    def save(self, *args, **kwargs):
        if self.rut:
            self.rut = normalize_chilean_rut(
                self.rut
            )

        super().save(*args, **kwargs)

    @property
    def full_name(self):
        full_name = self.user.get_full_name().strip()

        if full_name:
            return full_name

        return self.user.username

    def __str__(self):
        return (
            f"{self.full_name} - "
            f"{self.profession}"
        )
from django.db import models

from apps.core.models import UUIDTimeStampedModel


class Organization(UUIDTimeStampedModel):
    """
    Organización propietaria de una o más sucursales.

    Ejemplo:
    Clínica Dental Annularity.
    """

    name = models.CharField(
        max_length=150,
    )

    legal_name = models.CharField(
        max_length=200,
        blank=True,
    )

    tax_id = models.CharField(
        max_length=20,
        unique=True,
        help_text="RUT u otro identificador tributario.",
    )

    email = models.EmailField(
        blank=True,
    )

    phone = models.CharField(
        max_length=30,
        blank=True,
    )

    is_active = models.BooleanField(
        default=True,
    )

    class Meta:
        ordering = ["name"]
        verbose_name = "Organización"
        verbose_name_plural = "Organizaciones"

    def __str__(self):
        return self.name


class Branch(UUIDTimeStampedModel):
    """
    Sucursal física perteneciente a una organización.
    """

    organization = models.ForeignKey(
        Organization,
        on_delete=models.PROTECT,
        related_name="branches",
    )

    name = models.CharField(
        max_length=150,
    )

    code = models.CharField(
        max_length=30,
    )

    address = models.CharField(
        max_length=250,
        blank=True,
    )

    commune = models.CharField(
        max_length=100,
        blank=True,
    )

    region = models.CharField(
        max_length=100,
        blank=True,
    )

    email = models.EmailField(
        blank=True,
    )

    phone = models.CharField(
        max_length=30,
        blank=True,
    )

    is_active = models.BooleanField(
        default=True,
    )

    class Meta:
        ordering = ["organization__name", "name"]

        verbose_name = "Sucursal"
        verbose_name_plural = "Sucursales"

        constraints = [
            models.UniqueConstraint(
                fields=["organization", "code"],
                name="unique_branch_code_per_organization",
            ),
        ]

        indexes = [
            models.Index(
                fields=["organization", "is_active"],
            ),
        ]

    def __str__(self):
        return f"{self.organization.name} - {self.name}"
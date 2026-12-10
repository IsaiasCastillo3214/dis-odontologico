from django.core.exceptions import ValidationError
from django.db import models
from django.db.models import Q
from django.utils import timezone

from apps.core.models import UUIDTimeStampedModel
from apps.core.validators import normalize_chilean_rut, validate_chilean_rut
from apps.organizations.models import Branch, Organization


class Patient(UUIDTimeStampedModel):
    """Identidad administrativa del paciente, separada por organización."""

    class DocumentType(models.TextChoices):
        RUT = "RUT", "RUT chileno"
        PASSPORT = "PASSPORT", "Pasaporte"
        OTHER = "OTHER", "Otro documento"
        NONE = "NONE", "Sin documento"

    organization = models.ForeignKey(
        Organization,
        on_delete=models.PROTECT,
        related_name="patients",
        verbose_name="Organización",
    )
    document_type = models.CharField(
        max_length=12,
        choices=DocumentType.choices,
        default=DocumentType.RUT,
        verbose_name="Tipo de documento",
    )
    document_number = models.CharField(
        max_length=40,
        blank=True,
        default="",
        verbose_name="Número de documento",
    )
    first_name = models.CharField(max_length=100, verbose_name="Nombres")
    paternal_last_name = models.CharField(
        max_length=100, verbose_name="Apellido paterno"
    )
    maternal_last_name = models.CharField(
        max_length=100, blank=True, verbose_name="Apellido materno"
    )
    birth_date = models.DateField(
        null=True, blank=True, verbose_name="Fecha de nacimiento"
    )
    phone = models.CharField(max_length=30, blank=True, verbose_name="Teléfono")
    email = models.EmailField(blank=True, verbose_name="Correo electrónico")
    is_active = models.BooleanField(default=True, verbose_name="Activo")
    branches = models.ManyToManyField(
        Branch,
        through="PatientBranch",
        related_name="patients",
        verbose_name="Sucursales autorizadas",
    )

    class Meta:
        verbose_name = "Paciente"
        verbose_name_plural = "Pacientes"
        ordering = ["paternal_last_name", "first_name", "id"]
        constraints = [
            models.UniqueConstraint(
                fields=["organization", "document_type", "document_number"],
                condition=~Q(document_number=""),
                name="uq_patient_document_per_organization",
            )
        ]
        indexes = [
            models.Index(fields=["organization", "is_active"]),
            models.Index(fields=["organization", "paternal_last_name"]),
        ]

    @property
    def full_name(self):
        return " ".join(
            part for part in (
                self.first_name,
                self.paternal_last_name,
                self.maternal_last_name,
            ) if part
        )

    def clean(self):
        super().clean()
        errors = {}

        self.first_name = (self.first_name or "").strip()
        self.paternal_last_name = (self.paternal_last_name or "").strip()
        self.maternal_last_name = (self.maternal_last_name or "").strip()
        self.document_number = (self.document_number or "").strip()
        self.phone = (self.phone or "").strip()
        self.email = (self.email or "").strip()

        if not self.first_name:
            errors["first_name"] = "Ingrese al menos un nombre."
        if not self.paternal_last_name:
            errors["paternal_last_name"] = "Ingrese el apellido paterno."

        if self.document_type == self.DocumentType.NONE:
            if self.document_number:
                errors["document_number"] = (
                    "No ingrese un número cuando el tipo sea 'Sin documento'."
                )
        elif not self.document_number:
            errors["document_number"] = "Ingrese el número de documento."
        elif self.document_type == self.DocumentType.RUT:
            self.document_number = normalize_chilean_rut(self.document_number)
            try:
                validate_chilean_rut(self.document_number)
            except ValidationError as exc:
                errors["document_number"] = exc.messages
        else:
            self.document_number = self.document_number.upper()

        if self.birth_date and self.birth_date > timezone.localdate():
            errors["birth_date"] = "La fecha de nacimiento no puede ser futura."

        if self.is_active and self.organization_id and not self.organization.is_active:
            errors["organization"] = "La organización se encuentra inactiva."

        if errors:
            raise ValidationError(errors)

    def save(self, *args, **kwargs):
        self.full_clean()
        return super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.full_name} - {self.organization.name}"


class PatientBranch(UUIDTimeStampedModel):
    """Vincula un paciente a sucursales de su misma organización."""

    patient = models.ForeignKey(
        Patient,
        on_delete=models.PROTECT,
        related_name="patient_branches",
        verbose_name="Paciente",
    )
    branch = models.ForeignKey(
        Branch,
        on_delete=models.PROTECT,
        related_name="patient_branches",
        verbose_name="Sucursal",
    )
    is_active = models.BooleanField(default=True, verbose_name="Activa")

    class Meta:
        verbose_name = "Sucursal de paciente"
        verbose_name_plural = "Sucursales de pacientes"
        constraints = [
            models.UniqueConstraint(
                fields=["patient", "branch"],
                name="uq_patient_branch_assignment",
            )
        ]

    def clean(self):
        super().clean()
        errors = {}
        if self.patient_id and self.branch_id:
            if self.patient.organization_id != self.branch.organization_id:
                errors["branch"] = (
                    "La sucursal debe pertenecer a la organización del paciente."
                )
            elif self.is_active and not self.branch.is_active:
                errors["branch"] = "No puede asociar una sucursal inactiva."
        if errors:
            raise ValidationError(errors)

    def save(self, *args, **kwargs):
        self.full_clean()
        return super().save(*args, **kwargs)

    def __str__(self):
        return f"{self.patient.full_name} - {self.branch.name}"

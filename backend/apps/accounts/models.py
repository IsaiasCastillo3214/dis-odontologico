from django.conf import settings
from django.contrib.auth.models import AbstractUser
from django.core.exceptions import ValidationError
from django.db import models

from apps.core.models import UUIDTimeStampedModel
from apps.organizations.models import Branch, Organization


class User(AbstractUser, UUIDTimeStampedModel):
    """
    Usuario principal del DIS.

    Representa la identidad de una persona dentro del sistema.

    Las organizaciones, sucursales y roles se administran
    mediante Membership para evitar acoplar esas relaciones
    directamente al usuario.
    """

    email = models.EmailField(
        unique=True,
    )

    def __str__(self):
        full_name = self.get_full_name().strip()

        if full_name:
            return full_name

        return self.username


class Role(UUIDTimeStampedModel):
    """
    Rol funcional que puede asignarse a un Membership.

    Ejemplos:
    - ADMIN
    - DENTIST
    - RECEPTION
    - ASSISTANT
    - CASHIER
    """

    code = models.CharField(
        max_length=50,
        unique=True,
    )

    name = models.CharField(
        max_length=100,
    )

    description = models.TextField(
        blank=True,
    )

    is_system = models.BooleanField(
        default=True,
    )

    is_active = models.BooleanField(
        default=True,
    )

    class Meta:
        ordering = ["name"]
        verbose_name = "Rol"
        verbose_name_plural = "Roles"

    def save(self, *args, **kwargs):
        if self.code:
            self.code = self.code.strip().upper()

        super().save(*args, **kwargs)

    def __str__(self):
        return self.name


class Membership(UUIDTimeStampedModel):
    """
    Relación entre un usuario y una organización.

    Un mismo usuario puede pertenecer a diferentes organizaciones,
    pero solo puede tener un Membership activo por organización.

    Los roles y sucursales se administran mediante tablas
    intermedias explícitas.
    """

    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.PROTECT,
        related_name="memberships",
    )

    organization = models.ForeignKey(
        Organization,
        on_delete=models.PROTECT,
        related_name="memberships",
    )

    roles = models.ManyToManyField(
        Role,
        through="MembershipRole",
        related_name="memberships",
    )

    branches = models.ManyToManyField(
        Branch,
        through="MembershipBranch",
        related_name="memberships",
    )

    all_branches_access = models.BooleanField(
        default=False,
        help_text=(
            "Permite acceso a todas las sucursales "
            "de la organización."
        ),
    )

    is_active = models.BooleanField(
        default=True,
    )

    class Meta:
        ordering = [
            "organization__name",
            "user__username",
        ]

        verbose_name = "Membresía"
        verbose_name_plural = "Membresías"

        constraints = [
            models.UniqueConstraint(
                fields=[
                    "user",
                    "organization",
                ],
                name="unique_user_membership_per_organization",
            ),
        ]

        indexes = [
            models.Index(
                fields=[
                    "organization",
                    "is_active",
                ],
            ),
            models.Index(
                fields=[
                    "user",
                    "is_active",
                ],
            ),
        ]

    def can_access_branch(self, branch):
        """
        Indica si el Membership puede acceder a una sucursal.
        """

        if not self.is_active:
            return False

        if branch.organization_id != self.organization_id:
            return False

        if self.all_branches_access:
            return True

        return self.branches.filter(
            pk=branch.pk,
        ).exists()

    def __str__(self):
        return (
            f"{self.user} - "
            f"{self.organization.name}"
        )


class MembershipRole(UUIDTimeStampedModel):
    """
    Asignación de un rol a un Membership.
    """

    membership = models.ForeignKey(
        Membership,
        on_delete=models.CASCADE,
        related_name="membership_roles",
    )

    role = models.ForeignKey(
        Role,
        on_delete=models.PROTECT,
        related_name="membership_roles",
    )

    class Meta:
        verbose_name = "Rol de membresía"
        verbose_name_plural = "Roles de membresía"

        constraints = [
            models.UniqueConstraint(
                fields=[
                    "membership",
                    "role",
                ],
                name="unique_role_per_membership",
            ),
        ]

    def __str__(self):
        return (
            f"{self.membership} - "
            f"{self.role.name}"
        )


class MembershipBranch(UUIDTimeStampedModel):
    """
    Asignación explícita de una sucursal a un Membership.
    """

    membership = models.ForeignKey(
        Membership,
        on_delete=models.CASCADE,
        related_name="membership_branches",
    )

    branch = models.ForeignKey(
        Branch,
        on_delete=models.PROTECT,
        related_name="membership_branches",
    )

    class Meta:
        verbose_name = "Sucursal de membresía"
        verbose_name_plural = "Sucursales de membresía"

        constraints = [
            models.UniqueConstraint(
                fields=[
                    "membership",
                    "branch",
                ],
                name="unique_branch_per_membership",
            ),
        ]

    def clean(self):
        super().clean()

        if (
            self.membership_id
            and self.branch_id
            and self.membership.organization_id
            != self.branch.organization_id
        ):
            raise ValidationError(
                {
                    "branch": (
                        "La sucursal debe pertenecer "
                        "a la misma organización "
                        "del Membership."
                    )
                }
            )

    def __str__(self):
        return (
            f"{self.membership} - "
            f"{self.branch.name}"
        )
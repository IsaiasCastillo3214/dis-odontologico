from apps.accounts.models import Membership
from apps.accounts.services import (
    get_user_administered_organizations,
)
from apps.organizations.models import Organization

from .models import Professional


def get_user_accessible_organizations(user):
    """
    Organizaciones activas a las que pertenece el usuario.

    A diferencia de get_user_administered_organizations(),
    aquí no se exige rol ADMIN.

    Esto permite, por ejemplo, que Recepción pueda consultar
    profesionales de su propia clínica.
    """

    queryset = Organization.objects.filter(
        is_active=True,
    )

    if (
        not user
        or not user.is_authenticated
        or not user.is_active
    ):
        return queryset.none()

    if user.is_superuser:
        return queryset

    return (
        queryset
        .filter(
            memberships__user=user,
            memberships__is_active=True,
        )
        .distinct()
    )


def get_user_visible_professionals(user):
    """
    Profesionales que el usuario puede visualizar.

    Solo se consideran profesionales asociados a usuarios
    que poseen un Membership activo con rol DENTIST dentro
    de alguna organización accesible para el usuario.
    """

    if (
        not user
        or not user.is_authenticated
        or not user.is_active
    ):
        return Professional.objects.none()

    queryset = (
        Professional.objects
        .select_related("user")
        .prefetch_related("specialties")
    )

    if user.is_superuser:
        return queryset

    organizations = get_user_accessible_organizations(
        user
    )

    return (
        queryset
        .filter(
            user__memberships__organization__in=organizations,
            user__memberships__organization__is_active=True,
            user__memberships__is_active=True,
            user__memberships__roles__code="DENTIST",
            user__memberships__roles__is_active=True,
        )
        .distinct()
    )


def get_professional_organizations(
    professional,
):
    """
    Organizaciones donde el profesional posee actualmente
    un Membership activo con rol DENTIST.
    """

    return (
        Organization.objects
        .filter(
            is_active=True,
            memberships__user=professional.user,
            memberships__is_active=True,
            memberships__roles__code="DENTIST",
            memberships__roles__is_active=True,
        )
        .distinct()
    )


def user_can_create_professional_for_user(
    requesting_user,
    target_user,
):
    """
    Determina si un usuario puede crear el perfil profesional
    de otro usuario.

    Un administrador local solo puede hacerlo si el usuario
    tiene rol DENTIST en una organización que administra.

    Si el futuro profesional ya pertenece a varias clínicas,
    todas deben ser administradas por quien realiza la operación.
    """

    if (
        not requesting_user
        or not requesting_user.is_authenticated
        or not requesting_user.is_active
    ):
        return False

    if requesting_user.is_superuser:
        return True

    administered_organizations = (
        get_user_administered_organizations(
            requesting_user
        )
    )

    dentist_organizations = (
        Organization.objects
        .filter(
            is_active=True,
            memberships__user=target_user,
            memberships__is_active=True,
            memberships__roles__code="DENTIST",
            memberships__roles__is_active=True,
        )
        .distinct()
    )

    if not dentist_organizations.exists():
        return False

    has_administered_organization = (
        dentist_organizations
        .filter(
            pk__in=administered_organizations.values(
                "pk"
            )
        )
        .exists()
    )

    if not has_administered_organization:
        return False

    has_unmanaged_organization = (
        dentist_organizations
        .exclude(
            pk__in=administered_organizations.values(
                "pk"
            )
        )
        .exists()
    )

    return not has_unmanaged_organization


def user_can_manage_professional(
    user,
    professional,
):
    """
    Determina si el usuario puede modificar los datos
    globales de un profesional.

    Si el profesional trabaja en varias organizaciones,
    todas deben ser administradas por el usuario.

    Esto evita que Clínica A modifique información que
    también utiliza Clínica B.
    """

    if (
        not user
        or not user.is_authenticated
        or not user.is_active
    ):
        return False

    if user.is_superuser:
        return True

    administered_organizations = (
        get_user_administered_organizations(
            user
        )
    )

    professional_organizations = (
        get_professional_organizations(
            professional
        )
    )

    if not professional_organizations.exists():
        return False

    has_access = (
        professional_organizations
        .filter(
            pk__in=administered_organizations.values(
                "pk"
            )
        )
        .exists()
    )

    if not has_access:
        return False

    has_unmanaged_organization = (
        professional_organizations
        .exclude(
            pk__in=administered_organizations.values(
                "pk"
            )
        )
        .exists()
    )

    return not has_unmanaged_organization
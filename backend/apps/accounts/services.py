from collections.abc import Iterable

from apps.organizations.models import Branch, Organization

from .models import Membership


def normalize_role_codes(
    role_codes: str | Iterable[str],
) -> set[str]:
    """
    Normaliza códigos de roles.

    Ejemplos:
    "admin" -> {"ADMIN"}
    ["admin", "dentist"] -> {"ADMIN", "DENTIST"}
    """

    if isinstance(role_codes, str):
        role_codes = [role_codes]

    return {
        str(code).strip().upper()
        for code in role_codes
        if str(code).strip()
    }


def get_user_active_memberships(user):
    """
    Obtiene las membresías activas del usuario
    dentro de organizaciones activas.
    """

    queryset = (
        Membership.objects
        .select_related(
            "user",
            "organization",
        )
        .prefetch_related(
            "roles",
            "branches",
        )
    )

    if (
        not user
        or not user.is_authenticated
        or not user.is_active
    ):
        return queryset.none()

    return queryset.filter(
        user=user,
        is_active=True,
        organization__is_active=True,
    )


def get_membership_accessible_branches(
    membership,
):
    """
    Obtiene las sucursales activas a las que
    puede acceder una membresía.

    Si all_branches_access=True, devuelve todas
    las sucursales activas de la organización.
    """

    queryset = Branch.objects.filter(
        organization=membership.organization,
        is_active=True,
    )

    if not membership.is_active:
        return queryset.none()

    if membership.all_branches_access:
        return queryset.order_by("name")

    return (
        queryset
        .filter(
            pk__in=membership.branches.filter(
                is_active=True,
            ).values("pk")
        )
        .order_by("name")
    )


def user_has_organization_role(
    user,
    organization: Organization,
    role_codes: str | Iterable[str],
) -> bool:
    """
    Comprueba si un usuario posee alguno de los roles
    indicados dentro de una organización específica.
    """

    if not user or not user.is_authenticated:
        return False

    if not user.is_active:
        return False

    if user.is_superuser:
        return True

    normalized_codes = normalize_role_codes(
        role_codes
    )

    if not normalized_codes:
        return False

    return Membership.objects.filter(
        user=user,
        organization=organization,
        organization__is_active=True,
        is_active=True,
        roles__code__in=normalized_codes,
        roles__is_active=True,
    ).exists()


def user_is_organization_admin(
    user,
    organization: Organization,
) -> bool:
    """
    Comprueba si el usuario es administrador
    de una organización.
    """

    return user_has_organization_role(
        user=user,
        organization=organization,
        role_codes="ADMIN",
    )


def user_can_access_branch(
    user,
    branch: Branch,
) -> bool:
    """
    Comprueba si un usuario puede operar
    en una determinada sucursal.
    """

    if not user or not user.is_authenticated:
        return False

    if not user.is_active:
        return False

    if user.is_superuser:
        return True

    if not branch.is_active:
        return False

    membership = (
        Membership.objects
        .filter(
            user=user,
            organization=branch.organization,
            organization__is_active=True,
            is_active=True,
        )
        .first()
    )

    if membership is None:
        return False

    if membership.all_branches_access:
        return True

    return membership.branches.filter(
        pk=branch.pk,
        is_active=True,
    ).exists()


def get_user_administered_organizations(
    user,
):
    """
    Organizaciones que el usuario puede administrar.

    El superusuario puede ver todas.
    Un usuario normal solamente aquellas donde
    posee una membresía activa con rol ADMIN.
    """

    queryset = Organization.objects.all()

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
            is_active=True,
            memberships__user=user,
            memberships__is_active=True,
            memberships__roles__code="ADMIN",
            memberships__roles__is_active=True,
        )
        .distinct()
    )


def get_user_administered_branches(
    user,
):
    """
    Sucursales pertenecientes a organizaciones
    que el usuario puede administrar.
    """

    organizations = (
        get_user_administered_organizations(
            user
        )
    )

    return (
        Branch.objects
        .select_related("organization")
        .filter(
            organization__in=organizations
        )
        .distinct()
    )
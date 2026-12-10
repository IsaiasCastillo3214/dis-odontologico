from django.db.models import Q

from apps.accounts.services import (
    get_membership_accessible_branches,
    get_user_active_memberships,
    get_user_administered_organizations,
    user_is_organization_admin,
)
from apps.organizations.models import Branch

from .models import (
    ProfessionalSchedule,
    ProfessionalUnavailability,
)


def get_user_accessible_branches(user):
    queryset = Branch.objects.filter(
        is_active=True,
        organization__is_active=True,
    )

    if (
        not user
        or not user.is_authenticated
        or not user.is_active
    ):
        return queryset.none()

    if user.is_superuser:
        return queryset

    branch_ids = set()

    for membership in get_user_active_memberships(user):
        branches = get_membership_accessible_branches(
            membership
        )

        branch_ids.update(
            branches.values_list("id", flat=True)
        )

    return queryset.filter(id__in=branch_ids)


def get_user_visible_schedules(user):
    branches = get_user_accessible_branches(user)

    return (
        ProfessionalSchedule.objects
        .select_related(
            "professional",
            "professional__user",
            "branch",
            "branch__organization",
        )
        .filter(branch__in=branches)
    )


def user_can_manage_schedule(user, schedule):
    if (
        not user
        or not user.is_authenticated
        or not user.is_active
    ):
        return False

    if user.is_superuser:
        return True

    return user_is_organization_admin(
        user=user,
        organization=schedule.branch.organization,
    )


def user_can_create_schedule_in_branch(user, branch):
    if (
        not user
        or not user.is_authenticated
        or not user.is_active
    ):
        return False

    if user.is_superuser:
        return True

    return user_is_organization_admin(
        user=user,
        organization=branch.organization,
    )


def get_user_visible_unavailabilities(user):
    """
    Bloqueos visibles para el usuario.

    Incluye bloqueos de sucursales accesibles y
    bloqueos generales de sus organizaciones.
    """

    queryset = (
        ProfessionalUnavailability.objects
        .select_related(
            "professional",
            "professional__user",
            "organization",
            "branch",
        )
    )

    if (
        not user
        or not user.is_authenticated
        or not user.is_active
    ):
        return queryset.none()

    if user.is_superuser:
        return queryset

    accessible_branches = get_user_accessible_branches(
        user
    )

    accessible_organization_ids = (
        accessible_branches.values("organization_id")
    )

    queryset = queryset.filter(
        Q(branch__in=accessible_branches)
        | Q(
            branch__isnull=True,
            organization_id__in=accessible_organization_ids,
        )
    )

    administered_organizations = (
        get_user_administered_organizations(user)
    )

    # Usuarios normales solo consultan bloqueos activos.
    # Administradores pueden consultar también los inactivos
    # de las organizaciones que administran.
    return (
        queryset
        .filter(
            Q(is_active=True)
            | Q(organization__in=administered_organizations)
        )
        .distinct()
    )


def user_can_manage_unavailability(user, unavailability):
    if (
        not user
        or not user.is_authenticated
        or not user.is_active
    ):
        return False

    if user.is_superuser:
        return True

    return user_is_organization_admin(
        user=user,
        organization=unavailability.organization,
    )
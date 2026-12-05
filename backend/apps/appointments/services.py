from apps.accounts.services import (
    get_membership_accessible_branches,
    get_user_active_memberships,
    user_is_organization_admin,
)
from apps.organizations.models import Branch

from .models import ProfessionalSchedule


def get_user_accessible_branches(user):
    """
    Devuelve las sucursales activas a las que
    el usuario puede acceder.
    """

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

    memberships = (
        get_user_active_memberships(
            user
        )
    )

    for membership in memberships:
        branches = (
            get_membership_accessible_branches(
                membership
            )
        )

        branch_ids.update(
            branches.values_list(
                "id",
                flat=True,
            )
        )

    return queryset.filter(
        id__in=branch_ids
    )


def get_user_visible_schedules(user):
    """
    Horarios pertenecientes a sucursales
    accesibles para el usuario.
    """

    branches = get_user_accessible_branches(
        user
    )

    return (
        ProfessionalSchedule.objects
        .select_related(
            "professional",
            "professional__user",
            "branch",
            "branch__organization",
        )
        .filter(
            branch__in=branches
        )
    )


def user_can_manage_schedule(
    user,
    schedule,
):
    """
    Solo un ADMIN de la organización correspondiente
    puede modificar horarios.

    Los superusuarios tienen acceso global.
    """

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
        organization=(
            schedule.branch.organization
        ),
    )


def user_can_create_schedule_in_branch(
    user,
    branch,
):
    """
    Comprueba si el usuario puede configurar
    horarios dentro de una sucursal.
    """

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
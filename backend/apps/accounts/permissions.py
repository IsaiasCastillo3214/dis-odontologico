from rest_framework.permissions import BasePermission

from apps.organizations.models import Branch, Organization

from .services import (
    user_can_access_branch,
    user_is_organization_admin,
)


def get_object_organization(obj):
    """
    Intenta obtener la organización relacionada
    con un objeto del dominio.
    """

    if isinstance(obj, Organization):
        return obj

    organization = getattr(
        obj,
        "organization",
        None,
    )

    if organization is not None:
        return organization

    branch = getattr(
        obj,
        "branch",
        None,
    )

    if branch is not None:
        return branch.organization

    return None


def get_object_branch(obj):
    """
    Intenta obtener la sucursal relacionada
    con un objeto del dominio.
    """

    if isinstance(obj, Branch):
        return obj

    branch = getattr(
        obj,
        "branch",
        None,
    )

    if branch is not None:
        return branch

    return None


class IsOrganizationAdmin(BasePermission):
    """
    Permite operar objetos únicamente a administradores
    de la organización asociada.

    Los superusuarios Django mantienen acceso global.
    """

    message = (
        "No tiene permisos de administración "
        "sobre esta organización."
    )

    def has_permission(
        self,
        request,
        view,
    ):
        return bool(
            request.user
            and request.user.is_authenticated
            and request.user.is_active
        )

    def has_object_permission(
        self,
        request,
        view,
        obj,
    ):
        if request.user.is_superuser:
            return True

        organization = get_object_organization(
            obj
        )

        if organization is None:
            return False

        return user_is_organization_admin(
            user=request.user,
            organization=organization,
        )


class HasBranchAccess(BasePermission):
    """
    Comprueba acceso del usuario a una sucursal.

    Se utilizará posteriormente en módulos como
    agenda, caja, inventario y atención clínica.
    """

    message = (
        "No tiene acceso a la sucursal "
        "asociada a este recurso."
    )

    def has_permission(
        self,
        request,
        view,
    ):
        return bool(
            request.user
            and request.user.is_authenticated
            and request.user.is_active
        )

    def has_object_permission(
        self,
        request,
        view,
        obj,
    ):
        if request.user.is_superuser:
            return True

        branch = get_object_branch(
            obj
        )

        if branch is None:
            return False

        return user_can_access_branch(
            user=request.user,
            branch=branch,
        )
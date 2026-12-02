from rest_framework.permissions import (
    BasePermission,
    SAFE_METHODS,
)

from .services import (
    user_can_manage_professional,
)


class CanAccessProfessional(BasePermission):
    """
    Permiso de acceso a profesionales.

    Las consultas se controlan además mediante get_queryset().

    Las modificaciones requieren permisos de administración
    sobre las organizaciones donde trabaja el profesional.
    """

    message = (
        "No tiene permisos para modificar "
        "este profesional."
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
        if request.method in SAFE_METHODS:
            return True

        return user_can_manage_professional(
            user=request.user,
            professional=obj,
        )
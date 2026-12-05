from rest_framework.permissions import (
    BasePermission,
    SAFE_METHODS,
)

from .services import (
    user_can_manage_schedule,
)


class CanAccessProfessionalSchedule(
    BasePermission
):
    """
    Los usuarios con acceso a una sucursal
    pueden consultar sus horarios.

    Solo administradores de la organización
    pueden modificarlos.
    """

    message = (
        "No tiene permisos para modificar "
        "este horario profesional."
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

        return user_can_manage_schedule(
            user=request.user,
            schedule=obj,
        )
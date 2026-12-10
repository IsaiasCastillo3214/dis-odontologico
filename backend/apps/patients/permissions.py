from rest_framework.permissions import BasePermission, SAFE_METHODS

from .services import user_can_edit_patient


class CanAccessPatient(BasePermission):
    message = "No tiene permisos para modificar este paciente."

    def has_permission(self, request, view):
        return bool(
            request.user
            and request.user.is_authenticated
            and request.user.is_active
        )

    def has_object_permission(self, request, view, obj):
        if request.method in SAFE_METHODS:
            return True  # get_queryset ya limita los pacientes visibles.
        return user_can_edit_patient(request.user, obj)

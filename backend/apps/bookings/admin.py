from django.contrib import admin
from .models import Appointment, AppointmentStatusEvent


@admin.register(Appointment)
class AppointmentAdmin(admin.ModelAdmin):
    """Consulta técnica; altas y cambios deben pasar por la API validada."""
    list_display = (
        "patient", "professional", "branch", "start_at", "end_at", "status",
    )
    list_filter = ("status", "branch__organization", "branch")
    search_fields = (
        "patient__first_name", "patient__paternal_last_name",
        "professional__user__first_name", "professional__user__last_name",
    )
    readonly_fields = [
        field.name for field in Appointment._meta.fields
    ]

    def has_module_permission(self, request):
        return bool(request.user.is_active and request.user.is_superuser)

    def has_view_permission(self, request, obj=None):
        return bool(request.user.is_active and request.user.is_superuser)

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False


@admin.register(AppointmentStatusEvent)
class AppointmentStatusEventAdmin(admin.ModelAdmin):
    list_display = ("appointment", "from_status", "to_status", "changed_by", "created_at")
    list_filter = ("to_status", "created_at")
    readonly_fields = [field.name for field in AppointmentStatusEvent._meta.fields]

    def has_module_permission(self, request):
        return bool(request.user.is_active and request.user.is_superuser)

    def has_view_permission(self, request, obj=None):
        return bool(request.user.is_active and request.user.is_superuser)

    def has_add_permission(self, request):
        return False

    def has_change_permission(self, request, obj=None):
        return False

    def has_delete_permission(self, request, obj=None):
        return False

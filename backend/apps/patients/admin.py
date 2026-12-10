from django.contrib import admin

from .models import Patient, PatientBranch


class PatientBranchInline(admin.TabularInline):
    model = PatientBranch
    extra = 1
    fields = ("branch", "is_active")


@admin.register(Patient)
class PatientAdmin(admin.ModelAdmin):
    list_display = (
        "full_name", "organization", "document_type",
        "document_number", "phone", "is_active",
    )
    search_fields = (
        "first_name", "paternal_last_name", "maternal_last_name",
        "document_number",
    )
    list_filter = ("organization", "document_type", "is_active")
    readonly_fields = ("id", "created_at", "updated_at")
    inlines = [PatientBranchInline]

    # Django Admin es la consola técnica global. Los ADMIN
    # de clínica utilizan la API del DIS, no Django Admin.
    def has_module_permission(self, request):
        return bool(request.user.is_active and request.user.is_superuser)

    def has_view_permission(self, request, obj=None):
        return bool(request.user.is_active and request.user.is_superuser)

    def has_add_permission(self, request):
        return bool(request.user.is_active and request.user.is_superuser)

    def has_change_permission(self, request, obj=None):
        return bool(request.user.is_active and request.user.is_superuser)

    def has_delete_permission(self, request, obj=None):
        return False

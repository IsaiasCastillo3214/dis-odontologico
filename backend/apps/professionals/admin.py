from django.contrib import admin

from .models import (
    Professional,
    Specialty,
)


@admin.register(Specialty)
class SpecialtyAdmin(admin.ModelAdmin):
    list_display = (
        "code",
        "name",
        "is_active",
    )

    search_fields = (
        "code",
        "name",
    )

    list_filter = (
        "is_active",
    )

    readonly_fields = (
        "id",
        "created_at",
        "updated_at",
    )


@admin.register(Professional)
class ProfessionalAdmin(admin.ModelAdmin):
    list_display = (
        "full_name",
        "rut",
        "profession",
        "registration_number",
        "is_active",
    )

    search_fields = (
        "rut",
        "user__username",
        "user__email",
        "user__first_name",
        "user__last_name",
        "profession",
        "registration_number",
    )

    list_filter = (
        "profession",
        "specialties",
        "is_active",
    )

    filter_horizontal = (
        "specialties",
    )

    readonly_fields = (
        "id",
        "created_at",
        "updated_at",
    )
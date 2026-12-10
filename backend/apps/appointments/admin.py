from django.contrib import admin

from .models import (
    ProfessionalSchedule,
    ProfessionalUnavailability,
)


@admin.register(ProfessionalSchedule)
class ProfessionalScheduleAdmin(admin.ModelAdmin):
    list_display = (
        "professional",
        "branch",
        "weekday",
        "start_time",
        "end_time",
        "valid_from",
        "valid_until",
        "is_active",
    )

    search_fields = (
        "professional__user__first_name",
        "professional__user__last_name",
        "professional__user__username",
        "professional__rut",
        "branch__name",
    )

    list_filter = (
        "weekday",
        "branch",
        "is_active",
    )

    readonly_fields = (
        "id",
        "created_at",
        "updated_at",
    )


@admin.register(ProfessionalUnavailability)
class ProfessionalUnavailabilityAdmin(admin.ModelAdmin):
    list_display = (
        "professional",
        "organization",
        "branch",
        "start_at",
        "end_at",
        "reason",
        "is_active",
    )

    search_fields = (
        "professional__user__first_name",
        "professional__user__last_name",
        "professional__rut",
        "organization__name",
        "branch__name",
    )

    list_filter = (
        "organization",
        "branch",
        "reason",
        "is_active",
    )

    readonly_fields = (
        "id",
        "created_at",
        "updated_at",
    )

    list_select_related = (
        "professional__user",
        "organization",
        "branch",
    )
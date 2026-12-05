from django.contrib import admin

from .models import ProfessionalSchedule


@admin.register(ProfessionalSchedule)
class ProfessionalScheduleAdmin(
    admin.ModelAdmin
):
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
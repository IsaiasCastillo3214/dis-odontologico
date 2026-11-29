from django.contrib import admin

from .models import Branch, Organization


@admin.register(Organization)
class OrganizationAdmin(admin.ModelAdmin):
    list_display = (
        "name",
        "tax_id",
        "email",
        "phone",
        "is_active",
        "created_at",
    )

    search_fields = (
        "name",
        "legal_name",
        "tax_id",
    )

    list_filter = (
        "is_active",
    )

    readonly_fields = (
        "id",
        "created_at",
        "updated_at",
    )


@admin.register(Branch)
class BranchAdmin(admin.ModelAdmin):
    list_display = (
        "name",
        "organization",
        "code",
        "commune",
        "region",
        "is_active",
    )

    search_fields = (
        "name",
        "code",
        "organization__name",
    )

    list_filter = (
        "organization",
        "is_active",
        "region",
    )

    readonly_fields = (
        "id",
        "created_at",
        "updated_at",
    )
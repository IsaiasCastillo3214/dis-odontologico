from django.contrib import admin
from django.contrib.auth.admin import UserAdmin as DjangoUserAdmin

from .models import (
    Membership,
    MembershipBranch,
    MembershipRole,
    Role,
    User,
)


@admin.register(User)
class UserAdmin(DjangoUserAdmin):
    list_display = (
        "username",
        "email",
        "first_name",
        "last_name",
        "is_active",
        "is_staff",
        "is_superuser",
    )

    search_fields = (
        "username",
        "email",
        "first_name",
        "last_name",
    )

    list_filter = (
        "is_active",
        "is_staff",
        "is_superuser",
    )

    readonly_fields = (
        "id",
        "created_at",
        "updated_at",
        "last_login",
        "date_joined",
    )


@admin.register(Role)
class RoleAdmin(admin.ModelAdmin):
    list_display = (
        "code",
        "name",
        "is_system",
        "is_active",
    )

    search_fields = (
        "code",
        "name",
    )

    list_filter = (
        "is_system",
        "is_active",
    )

    readonly_fields = (
        "id",
        "created_at",
        "updated_at",
    )


class MembershipRoleInline(admin.TabularInline):
    model = MembershipRole
    extra = 0


class MembershipBranchInline(admin.TabularInline):
    model = MembershipBranch
    extra = 0


@admin.register(Membership)
class MembershipAdmin(admin.ModelAdmin):
    list_display = (
        "user",
        "organization",
        "all_branches_access",
        "is_active",
        "created_at",
    )

    search_fields = (
        "user__username",
        "user__email",
        "user__first_name",
        "user__last_name",
        "organization__name",
    )

    list_filter = (
        "organization",
        "all_branches_access",
        "is_active",
    )

    readonly_fields = (
        "id",
        "created_at",
        "updated_at",
    )

    inlines = (
        MembershipRoleInline,
        MembershipBranchInline,
    )


@admin.register(MembershipRole)
class MembershipRoleAdmin(admin.ModelAdmin):
    list_display = (
        "membership",
        "role",
        "created_at",
    )

    search_fields = (
        "membership__user__username",
        "membership__user__email",
        "role__name",
        "role__code",
    )

    readonly_fields = (
        "id",
        "created_at",
        "updated_at",
    )


@admin.register(MembershipBranch)
class MembershipBranchAdmin(admin.ModelAdmin):
    list_display = (
        "membership",
        "branch",
        "created_at",
    )

    search_fields = (
        "membership__user__username",
        "membership__user__email",
        "branch__name",
        "branch__code",
    )

    readonly_fields = (
        "id",
        "created_at",
        "updated_at",
    )
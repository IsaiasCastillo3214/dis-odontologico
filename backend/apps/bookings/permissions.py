from django.db.models import Q

from apps.accounts.services import (
    get_membership_accessible_branches,
    get_user_active_memberships,
)

from .models import Appointment


def _memberships(user):
    if not user or not user.is_authenticated or not user.is_active:
        return []
    return list(
        get_user_active_memberships(user)
        .filter(organization__is_active=True)
        .prefetch_related("roles")
        .distinct()
    )


def _membership_roles(membership):
    return {role.code for role in membership.roles.all() if role.is_active}


def user_can_manage_booking(user, branch):
    if not user or not user.is_authenticated or not user.is_active:
        return False
    if not branch.is_active or not branch.organization.is_active:
        return False
    if user.is_superuser:
        return True

    for membership in _memberships(user):
        if membership.organization_id != branch.organization_id:
            continue
        roles = _membership_roles(membership)
        if "ADMIN" in roles:
            return True
        if "RECEPTION" in roles and get_membership_accessible_branches(
            membership
        ).filter(pk=branch.pk).exists():
            return True
    return False


def get_user_visible_bookings(user):
    queryset = Appointment.objects.select_related(
        "patient", "professional", "professional__user", "branch",
        "branch__organization", "created_by",
    )
    if not user or not user.is_authenticated or not user.is_active:
        return queryset.none()
    if user.is_superuser:
        return queryset

    combined = Q(pk__in=[])
    for membership in _memberships(user):
        roles = _membership_roles(membership)
        if "ADMIN" in roles:
            combined |= Q(branch__organization_id=membership.organization_id)
            continue
        accessible = get_membership_accessible_branches(membership).values("id")
        if "RECEPTION" in roles:
            combined |= Q(branch_id__in=accessible)
        elif "DENTIST" in roles:
            combined |= Q(
                branch_id__in=accessible,
                professional__user_id=user.pk,
            )

    return queryset.filter(combined).distinct()

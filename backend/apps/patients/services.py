from django.db.models import Prefetch, Q

from apps.accounts.models import Membership
from apps.accounts.services import (
    get_membership_accessible_branches,
    get_user_active_memberships,
    get_user_administered_organizations,
    user_is_organization_admin,
)
from .models import Patient, PatientBranch


PATIENT_READ_ROLES = ("ADMIN", "DENTIST", "RECEPTION", "ASSISTANT", "CASHIER")


def _has_active_role_membership(user, organization, roles):
    if not user or not user.is_authenticated or not user.is_active:
        return None
    return Membership.objects.filter(
        user=user,
        organization=organization,
        organization__is_active=True,
        is_active=True,
        roles__code__in=roles,
        roles__is_active=True,
    ).distinct().first()


def get_user_visible_patients(user):
    """Consulta segura: solo clínica administrada o sucursal autorizada."""
    queryset = Patient.objects.select_related("organization").prefetch_related(
        Prefetch(
            "patient_branches",
            queryset=PatientBranch.objects.filter(is_active=True).select_related("branch"),
            to_attr="active_branch_links",
        )
    )
    if not user or not user.is_authenticated or not user.is_active:
        return queryset.none()
    if user.is_superuser:
        return queryset

    admin_ids = list(get_user_administered_organizations(user).values_list("id", flat=True))
    branch_ids = set()
    memberships = get_user_active_memberships(user).filter(
        roles__code__in=PATIENT_READ_ROLES,
        roles__is_active=True,
    ).distinct()
    for membership in memberships:
        branch_ids.update(
            get_membership_accessible_branches(membership).values_list("id", flat=True)
        )

    return queryset.filter(
        organization__is_active=True,
    ).filter(
        Q(organization_id__in=admin_ids)
        | Q(patient_branches__branch_id__in=branch_ids,
            patient_branches__is_active=True)
    ).filter(
        Q(is_active=True) | Q(organization_id__in=admin_ids)
    ).distinct()


def user_can_create_patient(user, organization, branches):
    if not user or not user.is_authenticated or not user.is_active:
        return False
    if not organization.is_active or not branches:
        return False
    if any(not branch.is_active or branch.organization_id != organization.pk for branch in branches):
        return False
    if user.is_superuser or user_is_organization_admin(user, organization):
        return True
    membership = _has_active_role_membership(user, organization, ("RECEPTION",))
    if membership is None:
        return False
    allowed_ids = set(
        get_membership_accessible_branches(membership).values_list("id", flat=True)
    )
    return {branch.pk for branch in branches}.issubset(allowed_ids)


def user_can_edit_patient(user, patient):
    if not user or not user.is_authenticated or not user.is_active:
        return False
    if user.is_superuser or user_is_organization_admin(user, patient.organization):
        return True
    membership = _has_active_role_membership(
        user, patient.organization, ("RECEPTION",)
    )
    if membership is None:
        return False
    allowed_ids = get_membership_accessible_branches(membership).values("id")
    return PatientBranch.objects.filter(
        patient=patient,
        is_active=True,
        branch__is_active=True,
        branch_id__in=allowed_ids,
    ).exists()

"""Autorización clínica independiente de las fichas administrativas.

Ni RECEPTION ni ADMIN conceden lectura clínica por sí solos. Solo un DENTIST con
membresía en la sucursal Y una cita con el paciente (o superusuario) puede acceder.
"""
from django.db.models import Q
from rest_framework.exceptions import NotFound, ValidationError

from apps.accounts.services import get_membership_accessible_branches, get_user_active_memberships
from apps.organizations.models import Branch
from apps.patients.models import Patient, PatientBranch
from apps.bookings.models import Appointment

VISIBLE_STATES = ['SCHEDULED', 'CONFIRMED', 'ARRIVED', 'WAITING', 'IN_PROGRESS', 'COMPLETED']
NOTE_STATES = ['IN_PROGRESS', 'COMPLETED']


def resolve_branch(request):
    raw = request.query_params.get('branch')
    if not raw:
        raise ValidationError({'branch': 'Seleccione una sucursal.'})
    from uuid import UUID
    try:
        branch_id = UUID(raw)
    except (ValueError, TypeError, AttributeError) as exc:
        raise ValidationError({'branch': 'UUID de sucursal inválido.'}) from exc
    branch = Branch.objects.select_related('organization').filter(
        pk=branch_id, is_active=True, organization__is_active=True,
    ).first()
    if not branch:
        raise NotFound('Recurso no disponible.')
    return branch


def has_clinical_membership(user, branch):
    if not user or not user.is_authenticated or not user.is_active:
        return False
    if user.is_superuser:
        return True
    memberships = (get_user_active_memberships(user)
                   .filter(organization_id=branch.organization_id)
                   .prefetch_related('roles').distinct())
    for membership in memberships:
        if any(role.code == 'DENTIST' and role.is_active for role in membership.roles.all()):
            if get_membership_accessible_branches(membership).filter(pk=branch.pk).exists():
                return True
    return False


def accessible_patients(user, branch):
    """La restricción clínica se aplica en el servidor, nunca solo en el menú React."""
    queryset = Patient.objects.filter(
        organization_id=branch.organization_id, is_active=True,
        patient_branches__branch_id=branch.id,
        patient_branches__is_active=True,
    )
    if not has_clinical_membership(user, branch):
        return queryset.none()
    if user.is_superuser:
        return queryset.distinct()
    return queryset.filter(
        bookings__branch_id=branch.pk,
        bookings__professional__user_id=user.pk,
        bookings__status__in=VISIBLE_STATES,
    ).distinct()


def get_authorized_patient(user, branch, patient_id):
    try:
        return accessible_patients(user, branch).get(pk=patient_id)
    except (Patient.DoesNotExist, ValueError, TypeError):
        # No distinguimos entre paciente inexistente y paciente de otra clínica.
        raise NotFound('Recurso clínico no disponible.')


def eligible_appointments(user, branch, patient):
    qs = Appointment.objects.filter(branch=branch, patient=patient, status__in=NOTE_STATES)
    if not user.is_superuser:
        qs = qs.filter(professional__user_id=user.pk)
    return qs.order_by('-start_at')

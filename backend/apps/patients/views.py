from uuid import UUID

from django.db.models import Q
from rest_framework import viewsets
from rest_framework.exceptions import ValidationError
from rest_framework.pagination import PageNumberPagination

from apps.accounts.services import (
    user_can_access_branch,
    user_is_organization_admin,
)
from apps.organizations.models import Branch

from .permissions import CanAccessPatient
from .serializers import PatientSerializer
from .services import get_user_visible_patients


class PatientPagination(PageNumberPagination):
    page_size = 25
    page_size_query_param = "page_size"
    max_page_size = 100


def _parse_uuid(value, field_name):
    try:
        return UUID(value)
    except (TypeError, ValueError, AttributeError) as exc:
        raise ValidationError({field_name: "Indique un UUID válido."}) from exc


class PatientViewSet(viewsets.ModelViewSet):
    serializer_class = PatientSerializer
    permission_classes = [CanAccessPatient]
    pagination_class = PatientPagination
    http_method_names = ["get", "post", "put", "patch", "head", "options"]

    def get_queryset(self):
        queryset = get_user_visible_patients(self.request.user)
        params = self.request.query_params

        organization = params.get("organization")
        if organization:
            queryset = queryset.filter(
                organization_id=_parse_uuid(organization, "organization")
            )

        branch_id = params.get("branch")
        if branch_id:
            branch = Branch.objects.select_related("organization").filter(
                pk=_parse_uuid(branch_id, "branch"),
                is_active=True,
                organization__is_active=True,
            ).first()
            if branch is None or not (
                user_can_access_branch(self.request.user, branch)
                or user_is_organization_admin(self.request.user, branch.organization)
            ):
                return queryset.none()
            queryset = queryset.filter(
                organization=branch.organization,
                patient_branches__branch=branch,
                patient_branches__is_active=True,
            )

        search = params.get("search", "").strip()
        if search:
            if len(search) > 100:
                raise ValidationError({"search": "Máximo 100 caracteres."})
            queryset = queryset.filter(
                Q(first_name__icontains=search)
                | Q(paternal_last_name__icontains=search)
                | Q(maternal_last_name__icontains=search)
                | Q(document_number__icontains=search)
            )

        return queryset.distinct().order_by("paternal_last_name", "first_name", "id")

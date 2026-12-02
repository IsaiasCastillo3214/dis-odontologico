from django.db.models import Q
from rest_framework import (
    permissions,
    viewsets,
)
from rest_framework.exceptions import (
    PermissionDenied,
)

from apps.accounts.services import (
    user_can_access_branch,
)
from apps.organizations.models import (
    Branch,
)

from .models import (
    Professional,
    Specialty,
)
from .permissions import (
    CanAccessProfessional,
)
from .serializers import (
    ProfessionalReadSerializer,
    ProfessionalWriteSerializer,
    SpecialtySerializer,
)
from .services import (
    get_user_accessible_organizations,
    get_user_visible_professionals,
    user_can_create_professional_for_user,
)


class SpecialtyViewSet(
    viewsets.ReadOnlyModelViewSet
):
    """
    Catálogo de especialidades activas.
    """

    serializer_class = SpecialtySerializer

    permission_classes = [
        permissions.IsAuthenticated,
    ]

    def get_queryset(self):
        return Specialty.objects.filter(
            is_active=True
        ).order_by(
            "name"
        )


class ProfessionalViewSet(
    viewsets.ModelViewSet
):
    """
    API de profesionales.

    Permite consultar profesionales pertenecientes
    a organizaciones accesibles para el usuario.

    Las modificaciones están restringidas según
    las reglas de administración organizacional.
    """

    permission_classes = [
        CanAccessProfessional,
    ]

    http_method_names = [
        "get",
        "post",
        "put",
        "patch",
        "head",
        "options",
    ]

    def get_serializer_class(self):
        if self.action in {
            "create",
            "update",
            "partial_update",
        }:
            return ProfessionalWriteSerializer

        return ProfessionalReadSerializer

    def get_queryset(self):
        queryset = get_user_visible_professionals(
            self.request.user
        )

        organization_id = (
            self.request.query_params.get(
                "organization"
            )
        )

        if organization_id:
            accessible_organizations = (
                get_user_accessible_organizations(
                    self.request.user
                )
            )

            if not accessible_organizations.filter(
                pk=organization_id
            ).exists():
                return Professional.objects.none()

            queryset = queryset.filter(
                user__memberships__organization_id=(
                    organization_id
                ),
                user__memberships__is_active=True,
                user__memberships__roles__code=(
                    "DENTIST"
                ),
                user__memberships__roles__is_active=True,
            )

        branch_id = (
            self.request.query_params.get(
                "branch"
            )
        )

        if branch_id:
            branch = (
                Branch.objects
                .select_related(
                    "organization"
                )
                .filter(
                    pk=branch_id,
                    is_active=True,
                    organization__is_active=True,
                )
                .first()
            )

            if branch is None:
                return Professional.objects.none()

            if not user_can_access_branch(
                user=self.request.user,
                branch=branch,
            ):
                return Professional.objects.none()

            queryset = (
                queryset
                .filter(
                    user__memberships__organization=(
                        branch.organization
                    ),
                    user__memberships__is_active=True,
                    user__memberships__roles__code=(
                        "DENTIST"
                    ),
                    user__memberships__roles__is_active=True,
                )
                .filter(
                    Q(
                        user__memberships__all_branches_access=True
                    )
                    |
                    Q(
                        user__memberships__branches=branch
                    )
                )
            )

        return (
            queryset
            .distinct()
            .order_by(
                "user__last_name",
                "user__first_name",
                "user__username",
            )
        )

    def perform_create(
        self,
        serializer,
    ):
        target_user = (
            serializer.validated_data[
                "user"
            ]
        )

        if (
            not user_can_create_professional_for_user(
                requesting_user=self.request.user,
                target_user=target_user,
            )
        ):
            raise PermissionDenied(
                "No tiene permisos para crear "
                "el perfil profesional de este usuario."
            )

        serializer.save()
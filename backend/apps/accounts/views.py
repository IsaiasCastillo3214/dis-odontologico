from django.db.models import Q
from rest_framework import (
    permissions,
    viewsets,
)
from rest_framework.exceptions import (
    PermissionDenied,
)

from .models import Membership, Role
from .permissions import (
    IsOrganizationAdmin,
)
from .serializers import (
    MembershipReadSerializer,
    MembershipWriteSerializer,
    RoleSerializer,
)
from .services import (
    user_is_organization_admin,
)


class RoleViewSet(
    viewsets.ReadOnlyModelViewSet
):
    """
    Los roles del sistema pueden consultarse,
    pero no modificarse mediante esta API.
    """

    serializer_class = RoleSerializer
    permission_classes = [
        permissions.IsAuthenticated,
    ]

    def get_queryset(self):
        return Role.objects.filter(
            is_active=True
        ).order_by(
            "name"
        )


class MembershipViewSet(
    viewsets.ModelViewSet
):
    """
    Gestión de membresías de usuarios.

    Un administrador solo puede visualizar y
    administrar membresías de organizaciones
    donde tenga el rol ADMIN.

    Un superusuario puede administrar todas.
    """

    permission_classes = [
        IsOrganizationAdmin,
    ]

    http_method_names = [
        "get",
        "post",
        "put",
        "patch",
        "head",
        "options",
    ]

    def get_queryset(self):
        queryset = (
            Membership.objects
            .select_related(
                "user",
                "organization",
            )
            .prefetch_related(
                "roles",
                "branches",
            )
        )

        user = self.request.user

        if user.is_superuser:
            return queryset

        return (
            queryset
            .filter(
                Q(
                    organization__memberships__user=user,
                    organization__memberships__is_active=True,
                    organization__memberships__roles__code="ADMIN",
                    organization__memberships__roles__is_active=True,
                )
            )
            .distinct()
        )

    def get_serializer_class(self):
        if self.action in {
            "create",
            "update",
            "partial_update",
        }:
            return MembershipWriteSerializer

        return MembershipReadSerializer

    def perform_create(
        self,
        serializer,
    ):
        organization = (
            serializer.validated_data[
                "organization"
            ]
        )

        if not user_is_organization_admin(
            user=self.request.user,
            organization=organization,
        ):
            raise PermissionDenied(
                "No tiene permisos para crear "
                "membresías en esta organización."
            )

        serializer.save()
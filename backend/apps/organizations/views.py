from rest_framework.exceptions import (
    PermissionDenied,
)
from rest_framework.viewsets import (
    ModelViewSet,
)

from apps.accounts.permissions import (
    IsOrganizationAdmin,
)
from apps.accounts.services import (
    get_user_administered_branches,
    get_user_administered_organizations,
    user_is_organization_admin,
)

from .models import Branch, Organization
from .serializers import (
    BranchSerializer,
    OrganizationSerializer,
)


class OrganizationViewSet(
    ModelViewSet
):
    serializer_class = OrganizationSerializer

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
        """
        Un usuario solamente puede consultar organizaciones
        donde posee rol ADMIN.

        Los superusuarios ven todas.
        """

        return (
            get_user_administered_organizations(
                self.request.user
            )
            .order_by("name")
        )

    def perform_create(
        self,
        serializer,
    ):
        """
        Crear nuevas organizaciones es una operación
        de administración global de la plataforma.

        Un ADMIN de una clínica no puede crear
        organizaciones nuevas.
        """

        if not self.request.user.is_superuser:
            raise PermissionDenied(
                "Solo un administrador global puede "
                "crear organizaciones."
            )

        serializer.save()


class BranchViewSet(
    ModelViewSet
):
    serializer_class = BranchSerializer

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
        """
        Solo muestra sucursales pertenecientes a
        organizaciones administradas por el usuario.
        """

        return (
            get_user_administered_branches(
                self.request.user
            )
            .order_by(
                "organization__name",
                "name",
            )
        )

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
                "sucursales en esta organización."
            )

        serializer.save()
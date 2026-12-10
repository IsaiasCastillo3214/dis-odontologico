from uuid import UUID

from django.db.models import Q
from rest_framework import viewsets
from rest_framework.exceptions import (
    PermissionDenied,
    ValidationError,
)

from apps.accounts.services import (
    get_user_administered_organizations,
    user_can_access_branch,
    user_is_organization_admin,
)
from apps.organizations.models import Branch

from .permissions import (
    CanAccessProfessionalSchedule,
    CanAccessProfessionalUnavailability,
)
from .serializers import (
    ProfessionalScheduleSerializer,
    ProfessionalUnavailabilityReadSerializer,
    ProfessionalUnavailabilityWriteSerializer,
)
from .services import (
    get_user_visible_schedules,
    get_user_visible_unavailabilities,
    user_can_create_schedule_in_branch,
)


def parse_uuid_filter(value, field_name):
    try:
        return UUID(value)
    except (TypeError, ValueError, AttributeError) as exc:
        raise ValidationError(
            {
                field_name: (
                    "Debe indicar un UUID válido."
                )
            }
        ) from exc


class ProfessionalScheduleViewSet(
    viewsets.ModelViewSet
):
    serializer_class = ProfessionalScheduleSerializer

    permission_classes = [
        CanAccessProfessionalSchedule,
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
        queryset = get_user_visible_schedules(
            self.request.user
        )

        branch_id = self.request.query_params.get(
            "branch"
        )

        professional_id = self.request.query_params.get(
            "professional"
        )

        weekday = self.request.query_params.get(
            "weekday"
        )

        if branch_id:
            queryset = queryset.filter(
                branch_id=parse_uuid_filter(
                    branch_id,
                    "branch",
                )
            )

        if professional_id:
            queryset = queryset.filter(
                professional_id=parse_uuid_filter(
                    professional_id,
                    "professional",
                )
            )

        if weekday is not None:
            try:
                weekday_number = int(weekday)
            except (TypeError, ValueError) as exc:
                raise ValidationError(
                    {
                        "weekday": (
                            "Debe indicar un día entre 0 y 6."
                        )
                    }
                ) from exc

            if weekday_number not in range(7):
                raise ValidationError(
                    {
                        "weekday": (
                            "Debe indicar un día entre 0 y 6."
                        )
                    }
                )

            queryset = queryset.filter(
                weekday=weekday_number
            )

        return queryset.order_by(
            "weekday",
            "start_time",
        )

    def perform_create(self, serializer):
        branch = serializer.validated_data["branch"]

        if not user_can_create_schedule_in_branch(
            user=self.request.user,
            branch=branch,
        ):
            raise PermissionDenied(
                "No tiene permisos para crear "
                "horarios en esta sucursal."
            )

        serializer.save()


class ProfessionalUnavailabilityViewSet(
    viewsets.ModelViewSet
):
    """
    API de bloqueos y ausencias.

    Lectura: usuarios con acceso a las sucursales.

    Escritura: administradores de la organización
    o superusuarios.
    """

    permission_classes = [
        CanAccessProfessionalUnavailability,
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
            return ProfessionalUnavailabilityWriteSerializer

        return ProfessionalUnavailabilityReadSerializer

    def get_serializer_context(self):
        context = super().get_serializer_context()

        organizations = get_user_administered_organizations(
            self.request.user
        )

        context["administered_organization_ids"] = set(
            organizations.values_list(
                "id",
                flat=True,
            )
        )

        return context

    def get_queryset(self):
        queryset = get_user_visible_unavailabilities(
            self.request.user
        )

        organization_id = self.request.query_params.get(
            "organization"
        )

        professional_id = self.request.query_params.get(
            "professional"
        )

        branch_id = self.request.query_params.get(
            "branch"
        )

        if organization_id:
            queryset = queryset.filter(
                organization_id=parse_uuid_filter(
                    organization_id,
                    "organization",
                )
            )

        if professional_id:
            queryset = queryset.filter(
                professional_id=parse_uuid_filter(
                    professional_id,
                    "professional",
                )
            )

        if branch_id:
            parsed_branch_id = parse_uuid_filter(
                branch_id,
                "branch",
            )

            branch = (
                Branch.objects
                .select_related("organization")
                .filter(
                    pk=parsed_branch_id,
                    is_active=True,
                    organization__is_active=True,
                )
                .first()
            )

            if (
                branch is None
                or not user_can_access_branch(
                    user=self.request.user,
                    branch=branch,
                )
            ):
                return queryset.none()

            # Incluir bloqueos propios de la sucursal y
            # bloqueos generales de su organización.
            queryset = (
                queryset
                .filter(
                    organization_id=branch.organization_id
                )
                .filter(
                    Q(branch_id=branch.pk)
                    | Q(branch__isnull=True)
                )
            )

        return queryset.order_by(
            "start_at",
            "professional__user__last_name",
        )

    def perform_create(self, serializer):
        organization = serializer.validated_data[
            "organization"
        ]

        if not user_is_organization_admin(
            user=self.request.user,
            organization=organization,
        ):
            raise PermissionDenied(
                "No tiene permisos para crear bloqueos "
                "en esta organización."
            )

        serializer.save()
from rest_framework import viewsets
from rest_framework.exceptions import (
    PermissionDenied,
)

from .models import ProfessionalSchedule
from .permissions import (
    CanAccessProfessionalSchedule,
)
from .serializers import (
    ProfessionalScheduleSerializer,
)
from .services import (
    get_user_visible_schedules,
    user_can_create_schedule_in_branch,
)


class ProfessionalScheduleViewSet(
    viewsets.ModelViewSet
):
    serializer_class = (
        ProfessionalScheduleSerializer
    )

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
        queryset = (
            get_user_visible_schedules(
                self.request.user
            )
        )

        branch_id = (
            self.request.query_params.get(
                "branch"
            )
        )

        professional_id = (
            self.request.query_params.get(
                "professional"
            )
        )

        weekday = (
            self.request.query_params.get(
                "weekday"
            )
        )

        if branch_id:
            queryset = queryset.filter(
                branch_id=branch_id
            )

        if professional_id:
            queryset = queryset.filter(
                professional_id=professional_id
            )

        if weekday is not None:
            queryset = queryset.filter(
                weekday=weekday
            )

        return queryset.order_by(
            "weekday",
            "start_time",
        )

    def perform_create(
        self,
        serializer,
    ):
        branch = (
            serializer.validated_data[
                "branch"
            ]
        )

        if not user_can_create_schedule_in_branch(
            user=self.request.user,
            branch=branch,
        ):
            raise PermissionDenied(
                "No tiene permisos para crear "
                "horarios en esta sucursal."
            )

        serializer.save()
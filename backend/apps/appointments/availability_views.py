
import re
from datetime import date
from uuid import UUID

from django.conf import settings
from django.shortcuts import get_object_or_404

from rest_framework.exceptions import (
    NotFound,
    PermissionDenied,
    ValidationError,
)
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.professionals.models import Professional

from .availability import (
    ALLOWED_DURATIONS,
    ALLOWED_STEPS,
    calculate_base_availability,
    professional_can_work_in_branch,
)
from .services import get_user_accessible_branches


def _required_uuid(query_params, name):
    raw_value = query_params.get(name)

    if not raw_value:
        raise ValidationError({
            name: "Este parámetro es obligatorio."
        })

    try:
        return UUID(raw_value)
    except (ValueError, AttributeError, TypeError) as exc:
        raise ValidationError({
            name: "Debe indicar un UUID válido."
        }) from exc


def _required_date(query_params):
    raw_value = query_params.get("date")

    if not raw_value:
        raise ValidationError({
            "date": "Este parámetro es obligatorio."
        })

    if re.fullmatch(
        r"\d{4}-\d{2}-\d{2}",
        raw_value,
    ) is None:
        raise ValidationError({
            "date": "Use una fecha con formato AAAA-MM-DD."
        })

    try:
        selected_date = date.fromisoformat(raw_value)
    except ValueError as exc:
        raise ValidationError({
            "date": "La fecha indicada no es válida."
        }) from exc

    if not (
        date(1900, 1, 1)
        <= selected_date
        <= date(2100, 12, 31)
    ):
        raise ValidationError({
            "date": "Indique una fecha entre 1900 y 2100."
        })

    return selected_date


def _allowed_integer(
    query_params,
    name,
    default,
    allowed,
):
    raw_value = query_params.get(
        name,
        str(default),
    )

    try:
        value = int(raw_value)
    except (TypeError, ValueError) as exc:
        raise ValidationError({
            name: "Debe indicar un número entero válido."
        }) from exc

    if value not in allowed:
        allowed_values = ", ".join(
            map(str, allowed)
        )

        raise ValidationError({
            name: f"Valores permitidos: {allowed_values}."
        })

    return value


class ProfessionalAvailabilityView(APIView):
    """
    Disponibilidad base, visible únicamente en
    sucursales a las que el usuario tiene acceso.
    """

    permission_classes = [IsAuthenticated]

    http_method_names = [
        "get",
        "head",
        "options",
    ]

    def get(self, request):
        if not request.user.is_active:
            raise PermissionDenied(
                "El usuario se encuentra inactivo."
            )

        branch_id = _required_uuid(
            request.query_params,
            "branch",
        )

        professional_id = _required_uuid(
            request.query_params,
            "professional",
        )

        selected_date = _required_date(
            request.query_params,
        )

        duration_minutes = _allowed_integer(
            request.query_params,
            "duration",
            30,
            ALLOWED_DURATIONS,
        )

        step_minutes = _allowed_integer(
            request.query_params,
            "step",
            15,
            ALLOWED_STEPS,
        )

        branch = get_object_or_404(
            get_user_accessible_branches(
                request.user
            ).select_related(
                "organization"
            ),
            pk=branch_id,
        )

        professional = get_object_or_404(
            Professional.objects.select_related(
                "user"
            ).filter(
                is_active=True,
                user__is_active=True,
            ),
            pk=professional_id,
        )

        if not professional_can_work_in_branch(
            professional,
            branch,
        ):
            raise NotFound(
                "Profesional no habilitado para esta sucursal."
            )

        slots = calculate_base_availability(
            professional=professional,
            branch=branch,
            selected_date=selected_date,
            duration_minutes=duration_minutes,
            step_minutes=step_minutes,
        )

        return Response({
            "date": selected_date.isoformat(),
            "organization": str(
                branch.organization_id
            ),
            "branch": str(branch.pk),
            "branch_name": branch.name,
            "professional": str(professional.pk),
            "professional_name": professional.full_name,
            "timezone": settings.TIME_ZONE,
            "duration_minutes": duration_minutes,
            "step_minutes": step_minutes,
            "total_slots": len(slots),
            "slots": slots,
        })

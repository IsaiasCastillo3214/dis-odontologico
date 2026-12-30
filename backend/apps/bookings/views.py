from datetime import date, datetime, time, timedelta
from uuid import UUID
from zoneinfo import ZoneInfo

from django.conf import settings
from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import PermissionDenied, ValidationError
from rest_framework.pagination import PageNumberPagination
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response

from apps.organizations.models import Branch

from .models import Appointment
from .permissions import (
    get_user_visible_bookings,
    user_can_manage_booking,
    user_can_transition_booking,
)
from .serializers import (
    AppointmentCancelSerializer,
    AppointmentCreateSerializer,
    AppointmentReadSerializer,
    AppointmentRescheduleSerializer,
    AppointmentTransitionSerializer,
    AppointmentStatusEventSerializer,
)
from .services import (
    change_booking_status,
    create_booking,
    reschedule_booking,
)


class BookingPagination(PageNumberPagination):
    page_size = 25
    page_size_query_param = "page_size"
    max_page_size = 100


def _uuid(value, name):
    try:
        return UUID(value)
    except (TypeError, ValueError, AttributeError) as exc:
        raise ValidationError({name: "Indique un UUID válido."}) from exc


class AppointmentViewSet(viewsets.GenericViewSet):
    permission_classes = [IsAuthenticated]
    pagination_class = BookingPagination
    http_method_names = ["get", "post", "patch", "head", "options"]

    def get_queryset(self):
        queryset = get_user_visible_bookings(self.request.user)
        for name in ("branch", "professional", "patient"):
            raw_value = self.request.query_params.get(name)
            if raw_value:
                queryset = queryset.filter(**{f"{name}_id": _uuid(raw_value, name)})

        raw_date = self.request.query_params.get("date")
        if raw_date:
            try:
                selected_date = date.fromisoformat(raw_date)
                if selected_date.isoformat() != raw_date:
                    raise ValueError()
            except ValueError as exc:
                raise ValidationError({"date": "Use AAAA-MM-DD con una fecha válida."}) from exc
            tz = ZoneInfo(settings.TIME_ZONE)
            start = datetime.combine(selected_date, time.min, tzinfo=tz)
            end = datetime.combine(selected_date + timedelta(days=1), time.min, tzinfo=tz)
            queryset = queryset.filter(start_at__gte=start, start_at__lt=end)

        return queryset.order_by("start_at", "id")

    def _require_write(self, branch):
        if not user_can_manage_booking(self.request.user, branch):
            raise PermissionDenied("No tiene permisos para gestionar citas en esta sucursal.")

    def list(self, request):
        queryset = self.filter_queryset(self.get_queryset())
        page = self.paginate_queryset(queryset)
        if page is not None:
            serializer = AppointmentReadSerializer(page, many=True)
            return self.get_paginated_response(serializer.data)
        return Response(AppointmentReadSerializer(queryset, many=True).data)

    def retrieve(self, request, pk=None):
        return Response(AppointmentReadSerializer(self.get_object()).data)

    def create(self, request):
        # Comprobar autorización sobre una sucursal existente ANTES de
        # validar el serializer, cuyo queryset se filtra por el usuario.
        # Así, los usuarios sin permiso reciben 403 y no un 400 de campo.
        raw_branch = request.data.get("branch")
        try:
            branch_id = UUID(str(raw_branch))
        except (TypeError, ValueError, AttributeError):
            branch_id = None

        if branch_id is not None:
            branch = (
                Branch.objects
                .select_related("organization")
                .filter(pk=branch_id)
                .first()
            )
            if branch is not None:
                self._require_write(branch)

        serializer = AppointmentCreateSerializer(
            data=request.data, context={"request": request},
        )
        serializer.is_valid(raise_exception=True)
        fields = serializer.validated_data
        self._require_write(fields["branch"])
        booking = create_booking(
            **fields, created_by=request.user,
            chair_id=request.data.get('chair'), hold_token=request.data.get('hold_token'),
        )
        return Response(AppointmentReadSerializer(booking).data, status=status.HTTP_201_CREATED)

    def partial_update(self, request, pk=None):
        original = self.get_object()
        self._require_write(original.branch)
        serializer = AppointmentRescheduleSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        booking = reschedule_booking(
            booking=original, user=request.user,
            chair_id=request.data.get('chair'), hold_token=request.data.get('hold_token'),
            **serializer.validated_data,
        )
        return Response(AppointmentReadSerializer(booking).data)

    @action(detail=True, methods=["post"])
    def confirm(self, request, pk=None):
        original = self.get_object()
        self._require_write(original.branch)
        booking = change_booking_status(
            booking=original, target=Appointment.Status.CONFIRMED, changed_by=request.user,
        )
        return Response(AppointmentReadSerializer(booking).data)

    @action(detail=True, methods=["post"])
    def cancel(self, request, pk=None):
        original = self.get_object()
        self._require_write(original.branch)
        serializer = AppointmentCancelSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        booking = change_booking_status(
            booking=original, target=Appointment.Status.CANCELLED,
            changed_by=request.user, **serializer.validated_data,
        )
        return Response(AppointmentReadSerializer(booking).data)


    @action(detail=True, methods=["post"])
    def transition(self, request, pk=None):
        booking = self.get_object()  # Filtrado por la clínica/sucursal autorizada.
        serializer = AppointmentTransitionSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        new_status = serializer.validated_data["status"]
        if not user_can_transition_booking(request.user, booking, new_status):
            raise PermissionDenied("No está autorizado para realizar esta acción en la atención.")
        updated = change_booking_status(
            booking=booking, target=new_status,
            changed_by=request.user, note=serializer.validated_data["note"],
        )
        return Response(AppointmentReadSerializer(updated).data)

    @action(detail=True, methods=["get"])
    def history(self, request, pk=None):
        booking = self.get_object()
        changes = booking.status_events.select_related("changed_by").all()
        return Response(AppointmentStatusEventSerializer(changes, many=True).data)

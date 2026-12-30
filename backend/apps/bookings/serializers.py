from rest_framework import serializers

from apps.organizations.models import Branch
from apps.patients.models import Patient
from apps.patients.services import get_user_visible_patients
from apps.appointments.services import get_user_accessible_branches
from apps.professionals.models import Professional

from .models import Appointment, AppointmentStatusEvent


class AppointmentReadSerializer(serializers.ModelSerializer):
    patient_name = serializers.CharField(source="patient.full_name", read_only=True)
    professional_name = serializers.CharField(source="professional.full_name", read_only=True)
    branch_name = serializers.CharField(source="branch.name", read_only=True)
    organization = serializers.UUIDField(source="branch.organization_id", read_only=True)
    status_name = serializers.CharField(source="get_status_display", read_only=True)
    chair = serializers.SerializerMethodField()
    chair_name = serializers.SerializerMethodField()

    def get_chair(self, obj):
        allocation = getattr(obj, 'chair_allocation', None)
        return str(allocation.chair_id) if allocation and allocation.is_active else None

    def get_chair_name(self, obj):
        allocation = getattr(obj, 'chair_allocation', None)
        return allocation.chair.name if allocation and allocation.is_active else None

    class Meta:
        model = Appointment
        fields = (
            "id", "branch", "branch_name", "organization", "chair", "chair_name", "professional",
            "professional_name", "patient", "patient_name", "start_at", "end_at",
            "status", "status_name", "administrative_note", "cancellation_reason",
            "arrived_at", "waiting_at", "started_at", "completed_at", "no_show_at",
            "created_at", "updated_at",
        )


class AppointmentCreateSerializer(serializers.Serializer):
    branch = serializers.PrimaryKeyRelatedField(
        queryset=Branch.objects.filter(is_active=True, organization__is_active=True)
    )
    professional = serializers.PrimaryKeyRelatedField(
        queryset=Professional.objects.filter(is_active=True, user__is_active=True)
    )
    patient = serializers.PrimaryKeyRelatedField(
        queryset=Patient.objects.filter(is_active=True, organization__is_active=True)
    )
    start_at = serializers.DateTimeField()
    end_at = serializers.DateTimeField()
    administrative_note = serializers.CharField(max_length=250, required=False, allow_blank=True, default="")

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        request = self.context.get("request")
        if request is not None:
            self.fields["patient"].queryset = get_user_visible_patients(
                request.user
            ).filter(is_active=True)
            self.fields["branch"].queryset = get_user_accessible_branches(
                request.user
            )


class AppointmentRescheduleSerializer(serializers.Serializer):
    start_at = serializers.DateTimeField(required=True)
    end_at = serializers.DateTimeField(required=True)
    administrative_note = serializers.CharField(max_length=250, required=False, allow_blank=True)


class AppointmentCancelSerializer(serializers.Serializer):
    cancellation_reason = serializers.CharField(max_length=250, required=False, allow_blank=True, default="")


class AppointmentTransitionSerializer(serializers.Serializer):
    status = serializers.ChoiceField(choices=(
        "ARRIVED", "WAITING", "IN_PROGRESS", "COMPLETED", "NO_SHOW",
    ))
    note = serializers.CharField(max_length=250, required=False, allow_blank=True, default="")


class AppointmentStatusEventSerializer(serializers.ModelSerializer):
    changed_by_username = serializers.CharField(source="changed_by.username", read_only=True)

    class Meta:
        model = AppointmentStatusEvent
        fields = ("id", "from_status", "to_status", "changed_by_username", "note", "created_at")

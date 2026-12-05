from django.core.exceptions import (
    ValidationError as DjangoValidationError,
)
from rest_framework import serializers

from apps.organizations.models import Branch
from apps.professionals.models import Professional

from .models import ProfessionalSchedule


class ProfessionalScheduleSerializer(
    serializers.ModelSerializer
):
    professional_name = serializers.CharField(
        source="professional.full_name",
        read_only=True,
    )

    branch_name = serializers.CharField(
        source="branch.name",
        read_only=True,
    )

    organization_id = serializers.UUIDField(
        source="branch.organization_id",
        read_only=True,
    )

    organization_name = serializers.CharField(
        source="branch.organization.name",
        read_only=True,
    )

    weekday_name = serializers.CharField(
        source="get_weekday_display",
        read_only=True,
    )

    professional = (
        serializers.PrimaryKeyRelatedField(
            queryset=Professional.objects.filter(
                is_active=True,
            )
        )
    )

    branch = (
        serializers.PrimaryKeyRelatedField(
            queryset=Branch.objects.filter(
                is_active=True,
                organization__is_active=True,
            )
        )
    )

    class Meta:
        model = ProfessionalSchedule

        fields = (
            "id",
            "professional",
            "professional_name",
            "branch",
            "branch_name",
            "organization_id",
            "organization_name",
            "weekday",
            "weekday_name",
            "start_time",
            "end_time",
            "valid_from",
            "valid_until",
            "is_active",
            "created_at",
            "updated_at",
        )

        read_only_fields = (
            "id",
            "created_at",
            "updated_at",
        )

    def validate(self, attrs):
        instance = self.instance

        candidate = ProfessionalSchedule(
            pk=(
                instance.pk
                if instance
                else None
            ),
            professional=attrs.get(
                "professional",
                (
                    instance.professional
                    if instance
                    else None
                ),
            ),
            branch=attrs.get(
                "branch",
                (
                    instance.branch
                    if instance
                    else None
                ),
            ),
            weekday=attrs.get(
                "weekday",
                (
                    instance.weekday
                    if instance
                    else None
                ),
            ),
            start_time=attrs.get(
                "start_time",
                (
                    instance.start_time
                    if instance
                    else None
                ),
            ),
            end_time=attrs.get(
                "end_time",
                (
                    instance.end_time
                    if instance
                    else None
                ),
            ),
            valid_from=attrs.get(
                "valid_from",
                (
                    instance.valid_from
                    if instance
                    else None
                ),
            ),
            valid_until=attrs.get(
                "valid_until",
                (
                    instance.valid_until
                    if instance
                    else None
                ),
            ),
            is_active=attrs.get(
                "is_active",
                (
                    instance.is_active
                    if instance
                    else True
                ),
            ),
        )

        try:
            candidate.full_clean()

        except DjangoValidationError as exc:
            if hasattr(
                exc,
                "message_dict",
            ):
                raise serializers.ValidationError(
                    exc.message_dict
                ) from exc

            raise serializers.ValidationError(
                exc.messages
            ) from exc

        return attrs
from django.core.exceptions import (
    ValidationError as DjangoValidationError,
)
from rest_framework import serializers

from apps.organizations.models import (
    Branch,
    Organization,
)
from apps.professionals.models import Professional

from .models import (
    ProfessionalSchedule,
    ProfessionalUnavailability,
)


def raise_api_validation_error(exc):
    if hasattr(exc, "message_dict"):
        raise serializers.ValidationError(
            exc.message_dict
        ) from exc

    raise serializers.ValidationError(
        exc.messages
    ) from exc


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

    professional = serializers.PrimaryKeyRelatedField(
        queryset=Professional.objects.filter(
            is_active=True,
        ),
    )

    branch = serializers.PrimaryKeyRelatedField(
        queryset=Branch.objects.filter(
            is_active=True,
            organization__is_active=True,
        ),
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
            professional=attrs.get(
                "professional",
                instance.professional if instance else None,
            ),
            branch=attrs.get(
                "branch",
                instance.branch if instance else None,
            ),
            weekday=attrs.get(
                "weekday",
                instance.weekday if instance else None,
            ),
            start_time=attrs.get(
                "start_time",
                instance.start_time if instance else None,
            ),
            end_time=attrs.get(
                "end_time",
                instance.end_time if instance else None,
            ),
            valid_from=attrs.get(
                "valid_from",
                instance.valid_from if instance else None,
            ),
            valid_until=attrs.get(
                "valid_until",
                instance.valid_until if instance else None,
            ),
            is_active=attrs.get(
                "is_active",
                instance.is_active if instance else True,
            ),
        )

        if instance:
            candidate.pk = instance.pk

        try:
            candidate.full_clean()
        except DjangoValidationError as exc:
            raise_api_validation_error(exc)

        return attrs


class ProfessionalUnavailabilityReadSerializer(
    serializers.ModelSerializer
):
    professional_name = serializers.CharField(
        source="professional.full_name",
        read_only=True,
    )

    organization_name = serializers.CharField(
        source="organization.name",
        read_only=True,
    )

    branch_name = serializers.SerializerMethodField()

    scope = serializers.SerializerMethodField()

    reason = serializers.SerializerMethodField()

    notes = serializers.SerializerMethodField()

    class Meta:
        model = ProfessionalUnavailability

        fields = (
            "id",
            "professional",
            "professional_name",
            "organization",
            "organization_name",
            "branch",
            "branch_name",
            "scope",
            "start_at",
            "end_at",
            "reason",
            "notes",
            "is_active",
            "created_at",
            "updated_at",
        )

    def get_branch_name(self, obj):
        return obj.branch.name if obj.branch else None

    def get_scope(self, obj):
        if obj.branch_id is None:
            return "ORGANIZATION"

        return "BRANCH"

    def _can_view_internal_data(self, obj):
        request = self.context.get("request")

        if request is None:
            return False

        if request.user.is_superuser:
            return True

        organization_ids = self.context.get(
            "administered_organization_ids",
            set(),
        )

        return obj.organization_id in organization_ids

    def get_reason(self, obj):
        if self._can_view_internal_data(obj):
            return obj.reason

        return None

    def get_notes(self, obj):
        if self._can_view_internal_data(obj):
            return obj.notes

        return None


class ProfessionalUnavailabilityWriteSerializer(
    serializers.ModelSerializer
):
    professional = serializers.PrimaryKeyRelatedField(
        queryset=Professional.objects.filter(
            is_active=True,
        ),
    )

    organization = serializers.PrimaryKeyRelatedField(
        queryset=Organization.objects.filter(
            is_active=True,
        ),
    )

    branch = serializers.PrimaryKeyRelatedField(
        queryset=Branch.objects.filter(
            is_active=True,
            organization__is_active=True,
        ),
        required=False,
        allow_null=True,
    )

    class Meta:
        model = ProfessionalUnavailability

        fields = (
            "id",
            "professional",
            "organization",
            "branch",
            "start_at",
            "end_at",
            "reason",
            "notes",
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

        # No permitimos cambiar la identidad ni el ámbito
        # de un bloqueo existente. Para hacerlo, se
        # desactiva el anterior y se crea uno nuevo.
        if instance:
            for field in (
                "professional",
                "organization",
                "branch",
            ):
                if field not in attrs:
                    continue

                new_value = attrs[field]
                new_id = (
                    new_value.pk
                    if new_value is not None
                    else None
                )

                current_id = getattr(
                    instance,
                    f"{field}_id",
                )

                if new_id != current_id:
                    raise serializers.ValidationError(
                        {
                            field: (
                                "No se puede cambiar este "
                                "campo en un bloqueo existente."
                            )
                        }
                    )

        candidate = ProfessionalUnavailability(
            professional=attrs.get(
                "professional",
                instance.professional if instance else None,
            ),
            organization=attrs.get(
                "organization",
                instance.organization if instance else None,
            ),
            branch=attrs.get(
                "branch",
                instance.branch if instance else None,
            ),
            start_at=attrs.get(
                "start_at",
                instance.start_at if instance else None,
            ),
            end_at=attrs.get(
                "end_at",
                instance.end_at if instance else None,
            ),
            reason=attrs.get(
                "reason",
                (
                    instance.reason
                    if instance
                    else ProfessionalUnavailability.Reason.BLOCK
                ),
            ),
            notes=attrs.get(
                "notes",
                instance.notes if instance else "",
            ),
            is_active=attrs.get(
                "is_active",
                instance.is_active if instance else True,
            ),
        )

        if instance:
            candidate.pk = instance.pk

        try:
            candidate.full_clean()
        except DjangoValidationError as exc:
            raise_api_validation_error(exc)

        return attrs

    def create(self, validated_data):
        try:
            return super().create(validated_data)
        except DjangoValidationError as exc:
            raise_api_validation_error(exc)

    def update(self, instance, validated_data):
        try:
            return super().update(
                instance,
                validated_data,
            )
        except DjangoValidationError as exc:
            raise_api_validation_error(exc)
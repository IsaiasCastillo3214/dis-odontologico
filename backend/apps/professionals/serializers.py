from django.core.exceptions import (
    ValidationError as DjangoValidationError,
)
from rest_framework import serializers

from apps.accounts.serializers import (
    UserSummarySerializer,
)
from apps.core.validators import (
    normalize_chilean_rut,
    validate_chilean_rut,
)

from .models import (
    Professional,
    Specialty,
)


class SpecialtySerializer(
    serializers.ModelSerializer
):
    class Meta:
        model = Specialty

        fields = (
            "id",
            "code",
            "name",
            "description",
            "is_active",
        )


class ProfessionalReadSerializer(
    serializers.ModelSerializer
):
    user = UserSummarySerializer(
        read_only=True,
    )

    specialties = SpecialtySerializer(
        many=True,
        read_only=True,
    )

    full_name = serializers.CharField(
        read_only=True,
    )

    class Meta:
        model = Professional

        fields = (
            "id",
            "user",
            "full_name",
            "rut",
            "profession",
            "registration_number",
            "specialties",
            "is_active",
            "created_at",
            "updated_at",
        )


class ProfessionalWriteSerializer(
    serializers.ModelSerializer
):
    rut = serializers.CharField(
        max_length=12,
    )

    specialties = (
        serializers.PrimaryKeyRelatedField(
            many=True,
            queryset=Specialty.objects.filter(
                is_active=True,
            ),
            required=False,
        )
    )

    class Meta:
        model = Professional

        fields = (
            "id",
            "user",
            "rut",
            "profession",
            "registration_number",
            "specialties",
            "is_active",
        )

        read_only_fields = (
            "id",
        )

    def validate_rut(
        self,
        value,
    ):
        normalized_rut = (
            normalize_chilean_rut(
                value
            )
        )

        try:
            validate_chilean_rut(
                normalized_rut
            )
        except DjangoValidationError as exc:
            raise serializers.ValidationError(
                exc.messages
            ) from exc

        queryset = Professional.objects.filter(
            rut=normalized_rut
        )

        if self.instance:
            queryset = queryset.exclude(
                pk=self.instance.pk
            )

        if queryset.exists():
            raise serializers.ValidationError(
                "Ya existe un profesional "
                "registrado con este RUT."
            )

        return normalized_rut

    def validate_user(
        self,
        user,
    ):
        if (
            self.instance
            and user.pk
            != self.instance.user_id
        ):
            raise serializers.ValidationError(
                "El usuario asociado al profesional "
                "no puede modificarse."
            )

        queryset = Professional.objects.filter(
            user=user
        )

        if self.instance:
            queryset = queryset.exclude(
                pk=self.instance.pk
            )

        if queryset.exists():
            raise serializers.ValidationError(
                "Este usuario ya posee un "
                "perfil profesional."
            )

        return user
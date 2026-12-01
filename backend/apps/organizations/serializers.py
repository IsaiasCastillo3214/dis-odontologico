from rest_framework import serializers

from .models import Branch, Organization


class OrganizationSerializer(
    serializers.ModelSerializer
):
    class Meta:
        model = Organization

        fields = (
            "id",
            "name",
            "legal_name",
            "tax_id",
            "email",
            "phone",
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
        """
        El estado global de una organización solo puede ser
        modificado por un superusuario de la plataforma.

        Esto evita que un administrador de clínica se
        deshabilite accidentalmente su propia organización.
        """

        request = self.context.get(
            "request"
        )

        if (
            self.instance
            and "is_active" in attrs
            and attrs["is_active"]
            != self.instance.is_active
        ):
            if (
                not request
                or not request.user.is_superuser
            ):
                raise serializers.ValidationError(
                    {
                        "is_active": (
                            "Solo un administrador global "
                            "puede cambiar el estado de "
                            "una organización."
                        )
                    }
                )

        return attrs


class BranchSerializer(
    serializers.ModelSerializer
):
    class Meta:
        model = Branch

        fields = (
            "id",
            "organization",
            "name",
            "code",
            "address",
            "commune",
            "region",
            "email",
            "phone",
            "is_active",
            "created_at",
            "updated_at",
        )

        read_only_fields = (
            "id",
            "created_at",
            "updated_at",
        )

    def validate_code(
        self,
        value,
    ):
        return value.strip().upper()

    def validate(
        self,
        attrs,
    ):
        organization = attrs.get(
            "organization",
            (
                self.instance.organization
                if self.instance
                else None
            ),
        )

        code = attrs.get(
            "code",
            (
                self.instance.code
                if self.instance
                else None
            ),
        )

        # Una sucursal no puede cambiar de organización
        # después de haber sido creada.
        if (
            self.instance
            and "organization" in attrs
            and attrs["organization"].pk
            != self.instance.organization_id
        ):
            raise serializers.ValidationError(
                {
                    "organization": (
                        "Una sucursal no puede "
                        "trasladarse a otra organización."
                    )
                }
            )

        if organization and code:
            queryset = Branch.objects.filter(
                organization=organization,
                code__iexact=code,
            )

            if self.instance:
                queryset = queryset.exclude(
                    pk=self.instance.pk,
                )

            if queryset.exists():
                raise serializers.ValidationError(
                    {
                        "code": (
                            "Ya existe una sucursal "
                            "con este código para "
                            "la organización."
                        )
                    }
                )

        return attrs
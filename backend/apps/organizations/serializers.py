from rest_framework import serializers

from .models import Branch, Organization


class OrganizationSerializer(serializers.ModelSerializer):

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


class BranchSerializer(serializers.ModelSerializer):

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

    def validate_code(self, value):
        return value.strip().upper()

    def validate(self, attrs):
        organization = attrs.get(
            "organization",
            getattr(self.instance, "organization", None),
        )

        code = attrs.get(
            "code",
            getattr(self.instance, "code", None),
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
                            "Ya existe una sucursal con este "
                            "código para la organización."
                        )
                    }
                )

        return attrs
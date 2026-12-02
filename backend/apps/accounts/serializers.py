from django.db import transaction
from rest_framework import serializers

from apps.organizations.models import (
    Branch,
    Organization,
)

from .models import (
    Membership,
    MembershipBranch,
    MembershipRole,
    Role,
    User,
)


class LoginSerializer(serializers.Serializer):
    username = serializers.CharField(
        max_length=150,
        trim_whitespace=True,
    )

    password = serializers.CharField(
        write_only=True,
        trim_whitespace=False,
    )


class CurrentUserSerializer(
    serializers.ModelSerializer
):
    has_professional_profile = (
        serializers.SerializerMethodField()
    )

    class Meta:
        model = User

        fields = (
            "id",
            "username",
            "email",
            "first_name",
            "last_name",
            "is_staff",
            "is_superuser",
            "has_professional_profile",
        )

    def get_has_professional_profile(
        self,
        obj,
    ):
        return hasattr(
            obj,
            "professional_profile",
        )


class UserSummarySerializer(
    serializers.ModelSerializer
):
    class Meta:
        model = User

        fields = (
            "id",
            "username",
            "email",
            "first_name",
            "last_name",
        )


class OrganizationSummarySerializer(
    serializers.ModelSerializer
):
    class Meta:
        model = Organization

        fields = (
            "id",
            "name",
            "tax_id",
        )


class BranchSummarySerializer(
    serializers.ModelSerializer
):
    class Meta:
        model = Branch

        fields = (
            "id",
            "name",
            "code",
            "commune",
            "region",
        )


class RoleSerializer(
    serializers.ModelSerializer
):
    class Meta:
        model = Role

        fields = (
            "id",
            "code",
            "name",
            "description",
            "is_system",
            "is_active",
        )


class MyRoleSerializer(
    serializers.Serializer
):
    code = serializers.CharField()

    name = serializers.CharField()


class MyBranchSerializer(
    serializers.Serializer
):
    id = serializers.UUIDField()

    name = serializers.CharField()

    code = serializers.CharField()

    address = serializers.CharField(
        allow_blank=True,
    )

    commune = serializers.CharField(
        allow_blank=True,
    )

    region = serializers.CharField(
        allow_blank=True,
    )


class MyOrganizationSerializer(
    serializers.Serializer
):
    membership_id = serializers.UUIDField(
        allow_null=True,
    )

    id = serializers.UUIDField()

    name = serializers.CharField()

    legal_name = serializers.CharField(
        allow_blank=True,
    )

    tax_id = serializers.CharField()

    email = serializers.EmailField(
        allow_blank=True,
    )

    phone = serializers.CharField(
        allow_blank=True,
    )

    roles = MyRoleSerializer(
        many=True,
    )

    all_branches_access = (
        serializers.BooleanField()
    )

    branches = MyBranchSerializer(
        many=True,
    )


class MembershipReadSerializer(
    serializers.ModelSerializer
):
    user = UserSummarySerializer(
        read_only=True,
    )

    organization = (
        OrganizationSummarySerializer(
            read_only=True,
        )
    )

    roles = RoleSerializer(
        many=True,
        read_only=True,
    )

    branches = BranchSummarySerializer(
        many=True,
        read_only=True,
    )

    class Meta:
        model = Membership

        fields = (
            "id",
            "user",
            "organization",
            "roles",
            "branches",
            "all_branches_access",
            "is_active",
            "created_at",
            "updated_at",
        )


class MembershipWriteSerializer(
    serializers.ModelSerializer
):
    roles = serializers.PrimaryKeyRelatedField(
        many=True,
        queryset=Role.objects.filter(
            is_active=True
        ),
    )

    branches = serializers.PrimaryKeyRelatedField(
        many=True,
        queryset=Branch.objects.filter(
            is_active=True
        ),
        required=False,
    )

    class Meta:
        model = Membership

        fields = (
            "id",
            "user",
            "organization",
            "roles",
            "branches",
            "all_branches_access",
            "is_active",
        )

        read_only_fields = (
            "id",
        )

    def validate(self, attrs):
        instance = self.instance

        user = attrs.get(
            "user",
            instance.user if instance else None,
        )

        organization = attrs.get(
            "organization",
            (
                instance.organization
                if instance
                else None
            ),
        )

        roles = attrs.get(
            "roles",
            (
                list(instance.roles.all())
                if instance
                else []
            ),
        )

        branches = attrs.get(
            "branches",
            (
                list(instance.branches.all())
                if instance
                else []
            ),
        )

        all_branches_access = attrs.get(
            "all_branches_access",
            (
                instance.all_branches_access
                if instance
                else False
            ),
        )

        if instance:
            if (
                "user" in attrs
                and user.pk != instance.user_id
            ):
                raise serializers.ValidationError(
                    {
                        "user": (
                            "El usuario de una membresía "
                            "no puede modificarse."
                        )
                    }
                )

            if (
                "organization" in attrs
                and organization.pk
                != instance.organization_id
            ):
                raise serializers.ValidationError(
                    {
                        "organization": (
                            "La organización de una "
                            "membresía no puede modificarse."
                        )
                    }
                )

        if not roles:
            raise serializers.ValidationError(
                {
                    "roles": (
                        "La membresía debe tener "
                        "al menos un rol."
                    )
                }
            )

        if organization:
            invalid_branches = [
                branch
                for branch in branches
                if (
                    branch.organization_id
                    != organization.pk
                )
            ]

            if invalid_branches:
                raise serializers.ValidationError(
                    {
                        "branches": (
                            "Todas las sucursales deben "
                            "pertenecer a la organización "
                            "de la membresía."
                        )
                    }
                )

        if (
            not all_branches_access
            and not branches
        ):
            raise serializers.ValidationError(
                {
                    "branches": (
                        "Debe asignar al menos una "
                        "sucursal o habilitar acceso "
                        "a todas las sucursales."
                    )
                }
            )

        if user and organization:
            duplicated = (
                Membership.objects
                .filter(
                    user=user,
                    organization=organization,
                )
            )

            if instance:
                duplicated = duplicated.exclude(
                    pk=instance.pk
                )

            if duplicated.exists():
                raise serializers.ValidationError(
                    {
                        "organization": (
                            "El usuario ya posee una "
                            "membresía en esta organización."
                        )
                    }
                )

        return attrs

    @staticmethod
    def _replace_roles(
        membership,
        roles,
    ):
        MembershipRole.objects.filter(
            membership=membership
        ).delete()

        MembershipRole.objects.bulk_create(
            [
                MembershipRole(
                    membership=membership,
                    role=role,
                )
                for role in roles
            ]
        )

    @staticmethod
    def _replace_branches(
        membership,
        branches,
    ):
        MembershipBranch.objects.filter(
            membership=membership
        ).delete()

        for branch in branches:
            relation = MembershipBranch(
                membership=membership,
                branch=branch,
            )

            relation.full_clean()
            relation.save()

    @transaction.atomic
    def create(
        self,
        validated_data,
    ):
        roles = validated_data.pop(
            "roles"
        )

        branches = validated_data.pop(
            "branches",
            [],
        )

        membership = Membership.objects.create(
            **validated_data
        )

        self._replace_roles(
            membership,
            roles,
        )

        if membership.all_branches_access:
            branches = []

        self._replace_branches(
            membership,
            branches,
        )

        return membership

    @transaction.atomic
    def update(
        self,
        instance,
        validated_data,
    ):
        roles = validated_data.pop(
            "roles",
            None,
        )

        branches = validated_data.pop(
            "branches",
            None,
        )

        for attribute, value in (
            validated_data.items()
        ):
            setattr(
                instance,
                attribute,
                value,
            )

        instance.save()

        if roles is not None:
            self._replace_roles(
                instance,
                roles,
            )

        if instance.all_branches_access:
            self._replace_branches(
                instance,
                [],
            )

        elif branches is not None:
            self._replace_branches(
                instance,
                branches,
            )

        return instance
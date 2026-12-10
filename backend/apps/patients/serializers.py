from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import IntegrityError, transaction
from rest_framework import serializers
from rest_framework.exceptions import PermissionDenied

from apps.accounts.services import user_is_organization_admin
from apps.organizations.models import Branch, Organization

from .models import Patient, PatientBranch
from .services import user_can_create_patient


def _convert_validation_error(exc):
    if hasattr(exc, "message_dict"):
        raise serializers.ValidationError(exc.message_dict) from exc
    raise serializers.ValidationError(exc.messages) from exc


class PatientSerializer(serializers.ModelSerializer):
    organization = serializers.PrimaryKeyRelatedField(
        queryset=Organization.objects.filter(is_active=True),
    )
    branch_ids = serializers.PrimaryKeyRelatedField(
        queryset=Branch.objects.filter(
            is_active=True, organization__is_active=True
        ),
        many=True,
        write_only=True,
        required=False,
    )
    branches = serializers.SerializerMethodField()
    full_name = serializers.CharField(read_only=True)

    class Meta:
        model = Patient
        fields = (
            "id", "organization", "document_type", "document_number",
            "first_name", "paternal_last_name", "maternal_last_name",
            "full_name", "birth_date", "phone", "email", "is_active",
            "branch_ids", "branches", "created_at", "updated_at",
        )
        read_only_fields = ("id", "created_at", "updated_at")

    def get_branches(self, obj):
        links = getattr(obj, "active_branch_links", None)
        if links is None:
            links = obj.patient_branches.filter(is_active=True).select_related("branch")
        return [
            {"id": str(link.branch_id), "name": link.branch.name, "code": link.branch.code}
            for link in links
            if link.branch.is_active
        ]

    def validate(self, attrs):
        request = self.context["request"]
        instance = self.instance
        organization = attrs.get(
            "organization", instance.organization if instance else None
        )
        branches = attrs.get("branch_ids")

        # Validar coherencia del ámbito antes de comprobar permisos.
        if branches is not None and any(
            branch.organization_id != organization.pk for branch in branches
        ):
            raise serializers.ValidationError({
                "branch_ids": "Todas las sucursales deben pertenecer a la clínica del paciente."
            })

        if instance is None:
            if not branches:
                raise serializers.ValidationError({
                    "branch_ids": "Seleccione al menos una sucursal."
                })
            if len({branch.pk for branch in branches}) != len(branches):
                raise serializers.ValidationError({
                    "branch_ids": "No repita la misma sucursal."
                })
            if not user_can_create_patient(request.user, organization, branches):
                raise PermissionDenied(
                    "No tiene autorización para registrar pacientes en esas sucursales."
                )
        else:
            if organization.pk != instance.organization_id:
                raise serializers.ValidationError({
                    "organization": "No es posible cambiar la organización del paciente."
                })
            if branches is not None:
                if not branches:
                    raise serializers.ValidationError({
                        "branch_ids": "El paciente debe conservar al menos una sucursal."
                    })
                if len({branch.pk for branch in branches}) != len(branches):
                    raise serializers.ValidationError({
                        "branch_ids": "No repita la misma sucursal."
                    })
                if not user_is_organization_admin(request.user, organization):
                    raise PermissionDenied(
                        "Solo un administrador puede modificar las sucursales del paciente."
                    )

        candidate = Patient(
            organization=organization,
            document_type=attrs.get(
                "document_type", instance.document_type if instance else Patient.DocumentType.RUT
            ),
            document_number=attrs.get(
                "document_number", instance.document_number if instance else ""
            ),
            first_name=attrs.get("first_name", instance.first_name if instance else ""),
            paternal_last_name=attrs.get(
                "paternal_last_name", instance.paternal_last_name if instance else ""
            ),
            maternal_last_name=attrs.get(
                "maternal_last_name", instance.maternal_last_name if instance else ""
            ),
            birth_date=attrs.get("birth_date", instance.birth_date if instance else None),
            phone=attrs.get("phone", instance.phone if instance else ""),
            email=attrs.get("email", instance.email if instance else ""),
            is_active=attrs.get("is_active", instance.is_active if instance else True),
        )
        if instance:
            candidate.pk = instance.pk
            # El candidato representa un registro existente.
            # Si "adding" sigue en True, Django compara el paciente
            # consigo mismo y reporta falsos duplicados de ID/documento.
            candidate._state.adding = False
        try:
            candidate.full_clean()
        except DjangoValidationError as exc:
            _convert_validation_error(exc)
        return attrs

    def create(self, validated_data):
        branches = validated_data.pop("branch_ids")
        try:
            with transaction.atomic():
                patient = Patient.objects.create(**validated_data)
                for branch in branches:
                    PatientBranch.objects.create(patient=patient, branch=branch)
                return patient
        except DjangoValidationError as exc:
            _convert_validation_error(exc)
        except IntegrityError as exc:
            raise serializers.ValidationError({
                "detail": "No fue posible crear el paciente por un conflicto de integridad."
            }) from exc

    def update(self, instance, validated_data):
        branches = validated_data.pop("branch_ids", None)
        try:
            with transaction.atomic():
                for key, value in validated_data.items():
                    setattr(instance, key, value)
                instance.save()
                if branches is not None:
                    wanted_ids = {branch.pk for branch in branches}
                    PatientBranch.objects.filter(patient=instance).exclude(
                        branch_id__in=wanted_ids
                    ).update(is_active=False)
                    for branch in branches:
                        link, _ = PatientBranch.objects.get_or_create(
                            patient=instance,
                            branch=branch,
                            defaults={"is_active": True},
                        )
                        if not link.is_active:
                            link.is_active = True
                            link.save()

                    # get_queryset() precarga active_branch_links con to_attr.
                    # Al agregar o desactivar sucursales, esa lista queda obsoleta.
                    # Eliminarla obliga al serializer de respuesta a consultar
                    # las asociaciones vigentes, sin devolver el estado anterior.
                    if hasattr(instance, "active_branch_links"):
                        delattr(instance, "active_branch_links")

                return instance
        except DjangoValidationError as exc:
            _convert_validation_error(exc)
        except IntegrityError as exc:
            raise serializers.ValidationError({
                "detail": "No fue posible actualizar el paciente por un conflicto de integridad."
            }) from exc

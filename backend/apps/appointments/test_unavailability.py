from datetime import datetime

from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.test import TestCase
from django.urls import reverse
from django.utils import timezone

from rest_framework import status
from rest_framework.test import APITestCase

from apps.accounts.models import (
    Membership,
    MembershipBranch,
    MembershipRole,
    Role,
)
from apps.organizations.models import (
    Branch,
    Organization,
)
from apps.professionals.models import Professional

from .models import ProfessionalUnavailability


class UnavailabilityFixtures:
    def prepare_data(self):
        User = get_user_model()

        self.admin_a = User.objects.create_user(
            username="admin_a",
            email="admina@test.local",
            password="TestPassword123!",
        )

        self.reception_a = User.objects.create_user(
            username="reception_a",
            email="receptiona@test.local",
            password="TestPassword123!",
        )

        self.dentist_a = User.objects.create_user(
            username="dentist_a",
            email="dentista@test.local",
            password="TestPassword123!",
        )

        self.dentist_b = User.objects.create_user(
            username="dentist_b",
            email="dentistb@test.local",
            password="TestPassword123!",
        )

        self.organization_a = Organization.objects.create(
            name="Clínica A",
            tax_id="76.500.001-1",
        )

        self.organization_b = Organization.objects.create(
            name="Clínica B",
            tax_id="76.500.002-2",
        )

        self.branch_a1 = Branch.objects.create(
            organization=self.organization_a,
            name="Sucursal Central",
            code="CENTRAL",
        )

        self.branch_a2 = Branch.objects.create(
            organization=self.organization_a,
            name="Sucursal Norte",
            code="NORTE",
        )

        self.branch_b = Branch.objects.create(
            organization=self.organization_b,
            name="Sucursal B",
            code="B",
        )

        self.admin_role = Role.objects.create(
            code="ADMIN",
            name="Administrador",
        )

        self.reception_role = Role.objects.create(
            code="RECEPTION",
            name="Recepción",
        )

        self.dentist_role = Role.objects.create(
            code="DENTIST",
            name="Odontólogo",
        )

        self._membership(
            self.admin_a,
            self.organization_a,
            self.admin_role,
            all_branches=True,
        )

        self._membership(
            self.reception_a,
            self.organization_a,
            self.reception_role,
            all_branches=False,
            branch=self.branch_a1,
        )

        self._membership(
            self.dentist_a,
            self.organization_a,
            self.dentist_role,
            all_branches=True,
        )

        self._membership(
            self.dentist_b,
            self.organization_b,
            self.dentist_role,
            all_branches=True,
        )

        self.professional_a = Professional.objects.create(
            user=self.dentist_a,
            rut="12.345.678-5",
        )

        self.professional_b = Professional.objects.create(
            user=self.dentist_b,
            rut="11.111.111-1",
        )

    def _membership(
        self,
        user,
        organization,
        role,
        all_branches,
        branch=None,
    ):
        membership = Membership.objects.create(
            user=user,
            organization=organization,
            all_branches_access=all_branches,
        )

        MembershipRole.objects.create(
            membership=membership,
            role=role,
        )

        if branch is not None:
            MembershipBranch.objects.create(
                membership=membership,
                branch=branch,
            )

        return membership

    @staticmethod
    def dt(hour, minute=0):
        return timezone.make_aware(
            datetime(2027, 1, 11, hour, minute)
        )

    def create_block(self, **overrides):
        values = {
            "professional": self.professional_a,
            "organization": self.organization_a,
            "branch": self.branch_a1,
            "start_at": self.dt(9),
            "end_at": self.dt(11),
            "reason": ProfessionalUnavailability.Reason.TRAINING,
            "notes": "Reunión interna.",
            "is_active": True,
        }

        values.update(overrides)

        return ProfessionalUnavailability.objects.create(
            **values
        )


class ProfessionalUnavailabilityModelTests(
    UnavailabilityFixtures,
    TestCase,
):
    def setUp(self):
        self.prepare_data()

    def test_branch_block_can_be_created(self):
        block = self.create_block()

        self.assertEqual(
            block.branch,
            self.branch_a1,
        )

    def test_organization_wide_block_can_be_created(self):
        block = self.create_block(
            branch=None
        )

        self.assertIsNone(block.branch)

    def test_end_before_start_is_rejected(self):
        with self.assertRaises(ValidationError):
            self.create_block(
                start_at=self.dt(12),
                end_at=self.dt(10),
            )

    def test_overlapping_branch_blocks_are_rejected(self):
        self.create_block()

        with self.assertRaises(ValidationError):
            self.create_block(
                start_at=self.dt(10),
                end_at=self.dt(12),
            )

    def test_adjacent_blocks_are_allowed(self):
        self.create_block()

        block = self.create_block(
            start_at=self.dt(11),
            end_at=self.dt(13),
        )

        self.assertIsNotNone(block.pk)

    def test_organization_wide_block_conflicts_with_branch(self):
        self.create_block()

        with self.assertRaises(ValidationError):
            self.create_block(
                branch=None,
                start_at=self.dt(10),
                end_at=self.dt(12),
            )

    def test_different_branches_can_have_separate_blocks(self):
        self.create_block()

        block = self.create_block(
            branch=self.branch_a2,
        )

        self.assertIsNotNone(block.pk)

    def test_other_organization_is_rejected(self):
        with self.assertRaises(ValidationError):
            self.create_block(
                organization=self.organization_b,
                branch=self.branch_b,
            )

    def test_branch_from_other_organization_is_rejected(self):
        with self.assertRaises(ValidationError):
            self.create_block(
                branch=self.branch_b,
            )

    def test_inactive_block_does_not_prevent_new_block(self):
        self.create_block(
            is_active=False
        )

        block = self.create_block()

        self.assertTrue(block.is_active)


class ProfessionalUnavailabilityAPITests(
    UnavailabilityFixtures,
    APITestCase,
):
    def setUp(self):
        self.prepare_data()

    def payload(self, **overrides):
        values = {
            "professional": str(self.professional_a.pk),
            "organization": str(self.organization_a.pk),
            "branch": str(self.branch_a1.pk),
            "start_at": "2027-01-11T09:00:00-03:00",
            "end_at": "2027-01-11T11:00:00-03:00",
            "reason": "TRAINING",
            "notes": "Capacitación interna.",
            "is_active": True,
        }

        values.update(overrides)
        return values

    def test_admin_can_create_block(self):
        self.client.force_authenticate(
            user=self.admin_a
        )

        response = self.client.post(
            reverse("appointments:unavailability-list"),
            self.payload(),
            format="json",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_201_CREATED,
        )

        self.assertEqual(
            ProfessionalUnavailability.objects.count(),
            1,
        )

    def test_reception_can_read_without_internal_reason(self):
        block = self.create_block()

        self.create_block(
            branch=self.branch_a2,
            start_at=self.dt(12),
            end_at=self.dt(13),
        )

        self.client.force_authenticate(
            user=self.reception_a
        )

        response = self.client.get(
            reverse("appointments:unavailability-list")
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_200_OK,
        )

        self.assertEqual(
            len(response.data),
            1,
        )

        self.assertEqual(
            response.data[0]["id"],
            str(block.pk),
        )

        self.assertIsNone(
            response.data[0]["reason"]
        )

        self.assertIsNone(
            response.data[0]["notes"]
        )

    def test_admin_can_read_internal_reason(self):
        self.create_block()

        self.client.force_authenticate(
            user=self.admin_a
        )

        response = self.client.get(
            reverse("appointments:unavailability-list")
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_200_OK,
        )

        self.assertEqual(
            response.data[0]["reason"],
            "TRAINING",
        )

    def test_reception_cannot_create_block(self):
        self.client.force_authenticate(
            user=self.reception_a
        )

        response = self.client.post(
            reverse("appointments:unavailability-list"),
            self.payload(),
            format="json",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_403_FORBIDDEN,
        )

    def test_admin_cannot_create_in_other_organization(self):
        self.client.force_authenticate(
            user=self.admin_a
        )

        response = self.client.post(
            reverse("appointments:unavailability-list"),
            self.payload(
                professional=str(self.professional_b.pk),
                organization=str(self.organization_b.pk),
                branch=str(self.branch_b.pk),
            ),
            format="json",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_403_FORBIDDEN,
        )

    def test_admin_cannot_modify_other_organization(self):
        block = self.create_block(
            professional=self.professional_b,
            organization=self.organization_b,
            branch=self.branch_b,
        )

        self.client.force_authenticate(
            user=self.admin_a
        )

        response = self.client.patch(
            reverse(
                "appointments:unavailability-detail",
                args=[block.pk],
            ),
            {"notes": "Cambio no autorizado."},
            format="json",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_404_NOT_FOUND,
        )

    def test_admin_cannot_move_block_to_other_organization(self):
        block = self.create_block()

        self.client.force_authenticate(
            user=self.admin_a
        )

        response = self.client.patch(
            reverse(
                "appointments:unavailability-detail",
                args=[block.pk],
            ),
            {
                "organization": str(self.organization_b.pk)
            },
            format="json",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_400_BAD_REQUEST,
        )

    def test_branch_filter_includes_organization_wide_block(self):
        block = self.create_block(
            branch=None
        )

        self.client.force_authenticate(
            user=self.reception_a
        )

        response = self.client.get(
            reverse("appointments:unavailability-list"),
            {
                "branch": str(self.branch_a1.pk)
            },
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_200_OK,
        )

        self.assertEqual(
            len(response.data),
            1,
        )

        self.assertEqual(
            response.data[0]["id"],
            str(block.pk),
        )

    def test_invalid_branch_uuid_returns_400(self):
        self.client.force_authenticate(
            user=self.admin_a
        )

        response = self.client.get(
            reverse("appointments:unavailability-list"),
            {"branch": "no-es-un-uuid"},
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_400_BAD_REQUEST,
        )

    def test_user_without_membership_sees_no_blocks(self):
        block = self.create_block()

        User = get_user_model()

        outsider = User.objects.create_user(
            username="externo",
            email="externo@test.local",
            password="TestPassword123!",
        )

        self.client.force_authenticate(
            user=outsider
        )

        response = self.client.get(
            reverse("appointments:unavailability-list")
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_200_OK,
        )

        self.assertEqual(
            response.data,
            [],
        )
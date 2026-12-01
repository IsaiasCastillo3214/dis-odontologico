from django.contrib.auth import (
    get_user_model,
)
from django.urls import reverse

from rest_framework import status
from rest_framework.test import APITestCase

from apps.organizations.models import (
    Branch,
    Organization,
)

from .models import (
    Membership,
    MembershipRole,
    Role,
)


class MembershipAPITests(
    APITestCase
):
    def setUp(self):
        user_model = get_user_model()

        self.superuser = (
            user_model.objects.create_superuser(
                username="root_admin",
                email="root@test.local",
                password="TestPassword123!",
            )
        )

        self.organization_admin = (
            user_model.objects.create_user(
                username="org_admin",
                email="orgadmin@test.local",
                password="TestPassword123!",
            )
        )

        self.worker = (
            user_model.objects.create_user(
                username="worker",
                email="worker@test.local",
                password="TestPassword123!",
            )
        )

        self.organization_a = (
            Organization.objects.create(
                name="Clínica A",
                legal_name="Clínica A SpA",
                tax_id="76.000.001-1",
            )
        )

        self.organization_b = (
            Organization.objects.create(
                name="Clínica B",
                legal_name="Clínica B SpA",
                tax_id="76.000.002-2",
            )
        )

        self.branch_a = Branch.objects.create(
            organization=self.organization_a,
            name="Sucursal A",
            code="A",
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

        self.dentist_role = Role.objects.create(
            code="DENTIST",
            name="Odontólogo",
        )

        self.admin_membership = (
            Membership.objects.create(
                user=self.organization_admin,
                organization=self.organization_a,
                all_branches_access=True,
            )
        )

        MembershipRole.objects.create(
            membership=self.admin_membership,
            role=self.admin_role,
        )

    def test_superuser_can_create_membership(
        self,
    ):
        self.client.force_authenticate(
            user=self.superuser
        )

        payload = {
            "user": str(
                self.worker.pk
            ),
            "organization": str(
                self.organization_a.pk
            ),
            "roles": [
                str(
                    self.dentist_role.pk
                )
            ],
            "branches": [
                str(
                    self.branch_a.pk
                )
            ],
            "all_branches_access": False,
            "is_active": True,
        }

        response = self.client.post(
            reverse(
                "accounts:membership-list"
            ),
            payload,
            format="json",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_201_CREATED,
        )

    def test_organization_admin_can_create_membership_in_own_organization(
        self,
    ):
        self.client.force_authenticate(
            user=self.organization_admin
        )

        payload = {
            "user": str(
                self.worker.pk
            ),
            "organization": str(
                self.organization_a.pk
            ),
            "roles": [
                str(
                    self.dentist_role.pk
                )
            ],
            "branches": [
                str(
                    self.branch_a.pk
                )
            ],
            "all_branches_access": False,
            "is_active": True,
        }

        response = self.client.post(
            reverse(
                "accounts:membership-list"
            ),
            payload,
            format="json",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_201_CREATED,
        )

    def test_admin_cannot_create_membership_in_other_organization(
        self,
    ):
        self.client.force_authenticate(
            user=self.organization_admin
        )

        payload = {
            "user": str(
                self.worker.pk
            ),
            "organization": str(
                self.organization_b.pk
            ),
            "roles": [
                str(
                    self.dentist_role.pk
                )
            ],
            "branches": [
                str(
                    self.branch_b.pk
                )
            ],
            "all_branches_access": False,
            "is_active": True,
        }

        response = self.client.post(
            reverse(
                "accounts:membership-list"
            ),
            payload,
            format="json",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_403_FORBIDDEN,
        )

    def test_branch_from_another_organization_is_rejected(
        self,
    ):
        self.client.force_authenticate(
            user=self.superuser
        )

        payload = {
            "user": str(
                self.worker.pk
            ),
            "organization": str(
                self.organization_a.pk
            ),
            "roles": [
                str(
                    self.dentist_role.pk
                )
            ],
            "branches": [
                str(
                    self.branch_b.pk
                )
            ],
            "all_branches_access": False,
            "is_active": True,
        }

        response = self.client.post(
            reverse(
                "accounts:membership-list"
            ),
            payload,
            format="json",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_400_BAD_REQUEST,
        )

    def test_admin_only_lists_memberships_from_own_organization(
        self,
    ):
        other_membership = Membership.objects.create(
            user=self.worker,
            organization=self.organization_b,
            all_branches_access=True,
        )

        MembershipRole.objects.create(
            membership=other_membership,
            role=self.dentist_role,
        )

        self.client.force_authenticate(
            user=self.organization_admin
        )

        response = self.client.get(
            reverse(
                "accounts:membership-list"
            )
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_200_OK,
        )

        returned_ids = {
            item["id"]
            for item in response.data
        }

        self.assertIn(
            str(
                self.admin_membership.pk
            ),
            returned_ids,
        )

        self.assertNotIn(
            str(
                other_membership.pk
            ),
            returned_ids,
        )
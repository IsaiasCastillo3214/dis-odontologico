from django.contrib.auth import (
    get_user_model,
)
from django.urls import reverse

from rest_framework import status
from rest_framework.test import APITestCase

from apps.accounts.models import (
    Membership,
    MembershipRole,
    Role,
)

from .models import Branch, Organization


class OrganizationSecurityTests(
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
                username="clinic_admin",
                email="clinicadmin@test.local",
                password="TestPassword123!",
            )
        )

        self.regular_user = (
            user_model.objects.create_user(
                username="regular_user",
                email="regular@test.local",
                password="TestPassword123!",
            )
        )

        self.organization_a = (
            Organization.objects.create(
                name="Clínica A",
                legal_name="Clínica A SpA",
                tax_id="76.100.001-1",
            )
        )

        self.organization_b = (
            Organization.objects.create(
                name="Clínica B",
                legal_name="Clínica B SpA",
                tax_id="76.100.002-2",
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

    def test_superuser_can_create_organization(
        self,
    ):
        self.client.force_authenticate(
            user=self.superuser
        )

        payload = {
            "name": "Clínica C",
            "legal_name": "Clínica C SpA",
            "tax_id": "76.100.003-3",
            "email": "c@test.cl",
            "phone": "",
            "is_active": True,
        }

        response = self.client.post(
            reverse(
                "organizations:organization-list"
            ),
            payload,
            format="json",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_201_CREATED,
        )

    def test_organization_admin_only_lists_own_organization(
        self,
    ):
        self.client.force_authenticate(
            user=self.organization_admin
        )

        response = self.client.get(
            reverse(
                "organizations:organization-list"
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
            str(self.organization_a.pk),
            returned_ids,
        )

        self.assertNotIn(
            str(self.organization_b.pk),
            returned_ids,
        )

    def test_regular_user_does_not_list_organizations(
        self,
    ):
        self.client.force_authenticate(
            user=self.regular_user
        )

        response = self.client.get(
            reverse(
                "organizations:organization-list"
            )
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_200_OK,
        )

        self.assertEqual(
            response.data,
            [],
        )

    def test_organization_admin_cannot_create_organization(
        self,
    ):
        self.client.force_authenticate(
            user=self.organization_admin
        )

        payload = {
            "name": "Clínica C",
            "legal_name": "Clínica C SpA",
            "tax_id": "76.100.003-3",
            "is_active": True,
        }

        response = self.client.post(
            reverse(
                "organizations:organization-list"
            ),
            payload,
            format="json",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_403_FORBIDDEN,
        )

    def test_organization_admin_can_update_own_organization(
        self,
    ):
        self.client.force_authenticate(
            user=self.organization_admin
        )

        response = self.client.patch(
            reverse(
                "organizations:organization-detail",
                args=[
                    self.organization_a.pk
                ],
            ),
            {
                "name": "Clínica A Actualizada"
            },
            format="json",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_200_OK,
        )

        self.organization_a.refresh_from_db()

        self.assertEqual(
            self.organization_a.name,
            "Clínica A Actualizada",
        )

    def test_organization_admin_cannot_disable_organization(
        self,
    ):
        self.client.force_authenticate(
            user=self.organization_admin
        )

        response = self.client.patch(
            reverse(
                "organizations:organization-detail",
                args=[
                    self.organization_a.pk
                ],
            ),
            {
                "is_active": False
            },
            format="json",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_400_BAD_REQUEST,
        )

    def test_organization_admin_can_create_branch_in_own_organization(
        self,
    ):
        self.client.force_authenticate(
            user=self.organization_admin
        )

        payload = {
            "organization": str(
                self.organization_a.pk
            ),
            "name": "Sucursal A2",
            "code": "A2",
            "address": "",
            "commune": "Santiago",
            "region": "Metropolitana",
            "email": "",
            "phone": "",
            "is_active": True,
        }

        response = self.client.post(
            reverse(
                "organizations:branch-list"
            ),
            payload,
            format="json",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_201_CREATED,
        )

    def test_organization_admin_cannot_create_branch_in_other_organization(
        self,
    ):
        self.client.force_authenticate(
            user=self.organization_admin
        )

        payload = {
            "organization": str(
                self.organization_b.pk
            ),
            "name": "Sucursal B2",
            "code": "B2",
            "address": "",
            "commune": "Santiago",
            "region": "Metropolitana",
            "email": "",
            "phone": "",
            "is_active": True,
        }

        response = self.client.post(
            reverse(
                "organizations:branch-list"
            ),
            payload,
            format="json",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_403_FORBIDDEN,
        )

    def test_branch_cannot_be_moved_to_another_organization(
        self,
    ):
        self.client.force_authenticate(
            user=self.organization_admin
        )

        response = self.client.patch(
            reverse(
                "organizations:branch-detail",
                args=[
                    self.branch_a.pk
                ],
            ),
            {
                "organization": str(
                    self.organization_b.pk
                )
            },
            format="json",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_400_BAD_REQUEST,
        )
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
    MembershipBranch,
    MembershipRole,
    Role,
)


class MyOrganizationsAPITests(
    APITestCase
):
    def setUp(self):
        user_model = get_user_model()

        self.user = (
            user_model.objects.create_user(
                username="dentist",
                email="dentist@test.local",
                password="TestPassword123!",
            )
        )

        self.superuser = (
            user_model.objects.create_superuser(
                username="root",
                email="root@test.local",
                password="TestPassword123!",
            )
        )

        self.organization_a = (
            Organization.objects.create(
                name="Clínica A",
                legal_name="Clínica A SpA",
                tax_id="76.300.001-1",
            )
        )

        self.organization_b = (
            Organization.objects.create(
                name="Clínica B",
                legal_name="Clínica B SpA",
                tax_id="76.300.002-2",
            )
        )

        self.branch_a1 = (
            Branch.objects.create(
                organization=self.organization_a,
                name="Sucursal A1",
                code="A1",
            )
        )

        self.branch_a2 = (
            Branch.objects.create(
                organization=self.organization_a,
                name="Sucursal A2",
                code="A2",
            )
        )

        self.branch_b1 = (
            Branch.objects.create(
                organization=self.organization_b,
                name="Sucursal B1",
                code="B1",
            )
        )

        self.dentist_role = (
            Role.objects.create(
                code="DENTIST",
                name="Odontólogo",
            )
        )

    def test_user_sees_own_organization(
        self,
    ):
        membership = (
            Membership.objects.create(
                user=self.user,
                organization=self.organization_a,
                all_branches_access=True,
            )
        )

        MembershipRole.objects.create(
            membership=membership,
            role=self.dentist_role,
        )

        self.client.force_authenticate(
            user=self.user
        )

        response = self.client.get(
            reverse(
                "accounts:my-organizations"
            )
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
            str(response.data[0]["id"]),
            str(self.organization_a.id),
        )

        self.assertEqual(
            response.data[0]["roles"][0]["code"],
            "DENTIST",
        )

    def test_user_with_all_branch_access_sees_all_branches(
        self,
    ):
        membership = (
            Membership.objects.create(
                user=self.user,
                organization=self.organization_a,
                all_branches_access=True,
            )
        )

        MembershipRole.objects.create(
            membership=membership,
            role=self.dentist_role,
        )

        self.client.force_authenticate(
            user=self.user
        )

        response = self.client.get(
            reverse(
                "accounts:my-organizations"
            )
        )

        self.assertEqual(
            len(
                response.data[0]["branches"]
            ),
            2,
        )

    def test_user_only_sees_assigned_branches(
        self,
    ):
        membership = (
            Membership.objects.create(
                user=self.user,
                organization=self.organization_a,
                all_branches_access=False,
            )
        )

        MembershipRole.objects.create(
            membership=membership,
            role=self.dentist_role,
        )

        MembershipBranch.objects.create(
            membership=membership,
            branch=self.branch_a1,
        )

        self.client.force_authenticate(
            user=self.user
        )

        response = self.client.get(
            reverse(
                "accounts:my-organizations"
            )
        )

        branches = (
            response.data[0]["branches"]
        )

        self.assertEqual(
            len(branches),
            1,
        )

        self.assertEqual(
            str(branches[0]["id"]),
            str(self.branch_a1.id),
        )

    def test_user_without_membership_gets_empty_list(
        self,
    ):
        self.client.force_authenticate(
            user=self.user
        )

        response = self.client.get(
            reverse(
                "accounts:my-organizations"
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

    def test_superuser_sees_all_organizations(
        self,
    ):
        self.client.force_authenticate(
            user=self.superuser
        )

        response = self.client.get(
            reverse(
                "accounts:my-organizations"
            )
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_200_OK,
        )

        organization_ids = {
            str(item["id"])
            for item in response.data
        }

        self.assertIn(
            str(self.organization_a.id),
            organization_ids,
        )

        self.assertIn(
            str(self.organization_b.id),
            organization_ids,
        )
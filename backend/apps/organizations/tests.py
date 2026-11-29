from django.contrib.auth import get_user_model
from django.urls import reverse

from rest_framework import status
from rest_framework.test import APITestCase

from .models import Organization


class OrganizationAPITests(APITestCase):

    def setUp(self):
        user_model = get_user_model()

        self.admin = user_model.objects.create_superuser(
            username="test_admin",
            email="admin@test.local",
            password="TestPassword123!",
        )

    def test_anonymous_user_cannot_list_organizations(self):
        response = self.client.get(
            reverse(
                "organizations:organization-list"
            )
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_403_FORBIDDEN,
        )

    def test_admin_can_create_organization(self):
        self.client.force_authenticate(
            user=self.admin
        )

        payload = {
            "name": "Clínica Test",
            "legal_name": "Clínica Test SpA",
            "tax_id": "76.000.000-0",
            "email": "contacto@test.cl",
            "phone": "+56200000000",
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

        self.assertEqual(
            Organization.objects.count(),
            1,
        )

        organization = Organization.objects.get()

        self.assertEqual(
            organization.name,
            "Clínica Test",
        )
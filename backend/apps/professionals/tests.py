from django.contrib.auth import (
    get_user_model,
)
from django.core.exceptions import (
    ValidationError,
)
from django.test import TestCase
from django.urls import reverse

from rest_framework import status
from rest_framework.test import APITestCase

from apps.accounts.models import (
    Membership,
    MembershipRole,
    Role,
)
from apps.core.validators import (
    normalize_chilean_rut,
    validate_chilean_rut,
)
from apps.organizations.models import (
    Branch,
    Organization,
)

from .models import (
    Professional,
    Specialty,
)


class ChileanRutTests(TestCase):
    def test_rut_is_normalized(self):
        result = normalize_chilean_rut(
            "12.345.678-5"
        )

        self.assertEqual(
            result,
            "12345678-5",
        )

    def test_valid_rut_passes_validation(self):
        try:
            validate_chilean_rut(
                "12.345.678-5"
            )
        except ValidationError:
            self.fail(
                "Un RUT válido fue rechazado."
            )

    def test_invalid_rut_fails_validation(self):
        with self.assertRaises(
            ValidationError
        ):
            validate_chilean_rut(
                "12.345.678-9"
            )


class ProfessionalModelTests(TestCase):
    def setUp(self):
        user_model = get_user_model()

        self.user = user_model.objects.create_user(
            username="dentist_test",
            email="dentist@test.local",
            password="TestPassword123!",
            first_name="Ana",
            last_name="Pérez",
        )

    def test_professional_can_be_created(
        self,
    ):
        professional = Professional.objects.create(
            user=self.user,
            rut="12.345.678-5",
            profession="Cirujano dentista",
            registration_number="TEST-001",
        )

        self.assertEqual(
            professional.rut,
            "12345678-5",
        )

        self.assertEqual(
            professional.full_name,
            "Ana Pérez",
        )

    def test_specialty_can_be_assigned(
        self,
    ):
        professional = Professional.objects.create(
            user=self.user,
            rut="12.345.678-5",
        )

        specialty = Specialty.objects.create(
            code="ENDO",
            name="Endodoncia",
        )

        professional.specialties.add(
            specialty
        )

        self.assertTrue(
            professional.specialties.filter(
                pk=specialty.pk
            ).exists()
        )


class ProfessionalAPITests(APITestCase):
    def setUp(self):
        user_model = get_user_model()

        self.superuser = (
            user_model.objects.create_superuser(
                username="root_admin",
                email="root@test.local",
                password="TestPassword123!",
            )
        )

        self.admin_a = (
            user_model.objects.create_user(
                username="admin_a",
                email="admina@test.local",
                password="TestPassword123!",
            )
        )

        self.reception_a = (
            user_model.objects.create_user(
                username="reception_a",
                email="reception@test.local",
                password="TestPassword123!",
            )
        )

        self.dentist_a = (
            user_model.objects.create_user(
                username="dentist_a",
                email="dentista@test.local",
                password="TestPassword123!",
                first_name="Ana",
                last_name="Pérez",
            )
        )

        self.dentist_b = (
            user_model.objects.create_user(
                username="dentist_b",
                email="dentistb@test.local",
                password="TestPassword123!",
                first_name="Pedro",
                last_name="González",
            )
        )

        self.new_dentist = (
            user_model.objects.create_user(
                username="new_dentist",
                email="newdentist@test.local",
                password="TestPassword123!",
                first_name="Carla",
                last_name="Soto",
            )
        )

        self.shared_dentist = (
            user_model.objects.create_user(
                username="shared_dentist",
                email="shared@test.local",
                password="TestPassword123!",
                first_name="Diego",
                last_name="Rojas",
            )
        )

        self.organization_a = (
            Organization.objects.create(
                name="Clínica A",
                legal_name="Clínica A SpA",
                tax_id="76.200.001-1",
            )
        )

        self.organization_b = (
            Organization.objects.create(
                name="Clínica B",
                legal_name="Clínica B SpA",
                tax_id="76.200.002-2",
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

        self.reception_role = Role.objects.create(
            code="RECEPTION",
            name="Recepción",
        )

        self._create_membership(
            self.admin_a,
            self.organization_a,
            self.admin_role,
        )

        self._create_membership(
            self.reception_a,
            self.organization_a,
            self.reception_role,
        )

        self._create_membership(
            self.dentist_a,
            self.organization_a,
            self.dentist_role,
        )

        self._create_membership(
            self.dentist_b,
            self.organization_b,
            self.dentist_role,
        )

        self._create_membership(
            self.new_dentist,
            self.organization_a,
            self.dentist_role,
        )

        self._create_membership(
            self.shared_dentist,
            self.organization_a,
            self.dentist_role,
        )

        self._create_membership(
            self.shared_dentist,
            self.organization_b,
            self.dentist_role,
        )

        self.professional_a = (
            Professional.objects.create(
                user=self.dentist_a,
                rut="12345678-5",
                registration_number="REG-A",
            )
        )

        self.professional_b = (
            Professional.objects.create(
                user=self.dentist_b,
                rut="11111111-1",
                registration_number="REG-B",
            )
        )

        self.shared_professional = (
            Professional.objects.create(
                user=self.shared_dentist,
                rut="9876543-3",
                registration_number="REG-SHARED",
            )
        )

        self.specialty = (
            Specialty.objects.create(
                code="ENDO",
                name="Endodoncia",
            )
        )

    def _create_membership(
        self,
        user,
        organization,
        role,
    ):
        membership = Membership.objects.create(
            user=user,
            organization=organization,
            all_branches_access=True,
        )

        MembershipRole.objects.create(
            membership=membership,
            role=role,
        )

        return membership

    def test_reception_only_lists_professionals_from_accessible_organization(
        self,
    ):
        self.client.force_authenticate(
            user=self.reception_a
        )

        response = self.client.get(
            reverse(
                "professionals:professional-list"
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
            str(self.professional_a.pk),
            returned_ids,
        )

        self.assertIn(
            str(self.shared_professional.pk),
            returned_ids,
        )

        self.assertNotIn(
            str(self.professional_b.pk),
            returned_ids,
        )

    def test_admin_can_create_professional_for_dentist_in_own_organization(
        self,
    ):
        self.client.force_authenticate(
            user=self.admin_a
        )

        payload = {
            "user": str(
                self.new_dentist.pk
            ),
            "rut": "22.222.222-2",
            "profession": "Cirujano dentista",
            "registration_number": "REG-NEW",
            "specialties": [
                str(self.specialty.pk)
            ],
            "is_active": True,
        }

        response = self.client.post(
            reverse(
                "professionals:professional-list"
            ),
            payload,
            format="json",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_201_CREATED,
        )

        professional = Professional.objects.get(
            user=self.new_dentist
        )

        self.assertEqual(
            professional.rut,
            "22222222-2",
        )

    def test_admin_cannot_create_professional_for_other_organization(
        self,
    ):
        other_user = get_user_model().objects.create_user(
            username="another_dentist_b",
            email="anotherb@test.local",
            password="TestPassword123!",
        )

        self._create_membership(
            other_user,
            self.organization_b,
            self.dentist_role,
        )

        self.client.force_authenticate(
            user=self.admin_a
        )

        payload = {
            "user": str(
                other_user.pk
            ),
            "rut": "1234567-4",
            "profession": "Cirujano dentista",
            "registration_number": "REG-X",
            "specialties": [],
            "is_active": True,
        }

        response = self.client.post(
            reverse(
                "professionals:professional-list"
            ),
            payload,
            format="json",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_403_FORBIDDEN,
        )

    def test_invalid_rut_is_rejected(
        self,
    ):
        self.client.force_authenticate(
            user=self.admin_a
        )

        payload = {
            "user": str(
                self.new_dentist.pk
            ),
            "rut": "12.345.678-9",
            "profession": "Cirujano dentista",
            "registration_number": "REG-X",
            "specialties": [],
            "is_active": True,
        }

        response = self.client.post(
            reverse(
                "professionals:professional-list"
            ),
            payload,
            format="json",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_400_BAD_REQUEST,
        )

    def test_admin_can_update_professional_from_own_organization(
        self,
    ):
        self.client.force_authenticate(
            user=self.admin_a
        )

        response = self.client.patch(
            reverse(
                "professionals:professional-detail",
                args=[
                    self.professional_a.pk
                ],
            ),
            {
                "profession": (
                    "Cirujano dentista"
                ),
                "registration_number": "REG-A-UPDATED",
            },
            format="json",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_200_OK,
        )

        self.professional_a.refresh_from_db()

        self.assertEqual(
            self.professional_a.registration_number,
            "REG-A-UPDATED",
        )

    def test_admin_cannot_modify_shared_professional(
        self,
    ):
        self.client.force_authenticate(
            user=self.admin_a
        )

        response = self.client.patch(
            reverse(
                "professionals:professional-detail",
                args=[
                    self.shared_professional.pk
                ],
            ),
            {
                "registration_number": (
                    "SHOULD-NOT-CHANGE"
                )
            },
            format="json",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_403_FORBIDDEN,
        )

    def test_superuser_can_modify_shared_professional(
        self,
    ):
        self.client.force_authenticate(
            user=self.superuser
        )

        response = self.client.patch(
            reverse(
                "professionals:professional-detail",
                args=[
                    self.shared_professional.pk
                ],
            ),
            {
                "registration_number": (
                    "REG-SHARED-UPDATED"
                )
            },
            format="json",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_200_OK,
        )

    def test_user_without_membership_sees_no_professionals(
        self,
    ):
        user_model = get_user_model()

        user = user_model.objects.create_user(
            username="without_membership",
            email="without@test.local",
            password="TestPassword123!",
        )

        self.client.force_authenticate(
            user=user
        )

        response = self.client.get(
            reverse(
                "professionals:professional-list"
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
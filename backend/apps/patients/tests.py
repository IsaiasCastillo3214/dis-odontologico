from datetime import date

from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.test import TestCase
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APITestCase

from apps.accounts.models import Membership, MembershipBranch, MembershipRole, Role
from apps.organizations.models import Branch, Organization

from .models import Patient, PatientBranch


class PatientFixtures:
    def prepare_data(self):
        User = get_user_model()
        self.admin = User.objects.create_user(
            username="pac_admin", email="pac_admin@test.local", password="TestPassword123!"
        )
        self.reception = User.objects.create_user(
            username="pac_reception", email="pac_reception@test.local", password="TestPassword123!"
        )
        self.other_reception = User.objects.create_user(
            username="pac_other_reception", email="pac_other_reception@test.local",
            password="TestPassword123!"
        )
        self.dentist = User.objects.create_user(
            username="pac_dentist", email="pac_dentist@test.local", password="TestPassword123!"
        )
        self.outsider = User.objects.create_user(
            username="pac_outsider", email="pac_outsider@test.local", password="TestPassword123!"
        )
        self.organization = Organization.objects.create(
            name="Clínica Uno", legal_name="Clínica Uno SpA", tax_id="76000001-1"
        )
        self.other_organization = Organization.objects.create(
            name="Clínica Dos", legal_name="Clínica Dos SpA", tax_id="76000002-2"
        )
        self.central = Branch.objects.create(
            organization=self.organization, name="Central", code="CENTRAL"
        )
        self.north = Branch.objects.create(
            organization=self.organization, name="Norte", code="NORTE"
        )
        self.other_branch = Branch.objects.create(
            organization=self.other_organization, name="Central Dos", code="CENTRAL"
        )
        self.admin_role = Role.objects.create(code="ADMIN", name="Administrador")
        self.reception_role = Role.objects.create(code="RECEPTION", name="Recepción")
        self.dentist_role = Role.objects.create(code="DENTIST", name="Odontólogo")
        self._membership(self.admin, self.organization, self.admin_role)
        self._membership(
            self.reception, self.organization, self.reception_role,
            branch=self.central,
        )
        self._membership(
            self.other_reception, self.other_organization,
            self.reception_role, branch=self.other_branch,
        )
        self._membership(
            self.dentist, self.organization, self.dentist_role,
            branch=self.central,
        )

    @staticmethod
    def _membership(user, organization, role, branch=None):
        membership = Membership.objects.create(
            user=user, organization=organization,
            all_branches_access=branch is None,
        )
        MembershipRole.objects.create(membership=membership, role=role)
        if branch:
            MembershipBranch.objects.create(membership=membership, branch=branch)
        return membership

    def create_patient(self, organization=None, branch=None, **changes):
        organization = organization or self.organization
        branch = branch or self.central
        values = {
            "organization": organization,
            "document_type": "RUT",
            "document_number": "12.345.678-5",
            "first_name": "Ana María",
            "paternal_last_name": "Pérez",
            "maternal_last_name": "Rojas",
            "birth_date": date(2000, 2, 15),
        }
        values.update(changes)
        patient = Patient.objects.create(**values)
        PatientBranch.objects.create(patient=patient, branch=branch)
        return patient


class PatientModelTests(PatientFixtures, TestCase):
    def setUp(self):
        self.prepare_data()

    def test_normalizes_and_validates_rut(self):
        patient = self.create_patient()
        self.assertEqual(patient.document_number, "12345678-5")
        self.assertEqual(patient.full_name, "Ana María Pérez Rojas")

    def test_invalid_rut_is_rejected(self):
        with self.assertRaises(ValidationError):
            self.create_patient(document_number="12345678-0")

    def test_repeated_rut_in_same_organization_is_rejected(self):
        self.create_patient()
        with self.assertRaises(ValidationError):
            self.create_patient(document_number="123456785")

    def test_same_rut_in_different_clinics_is_allowed(self):
        self.create_patient()
        patient = self.create_patient(
            organization=self.other_organization,
            branch=self.other_branch,
        )
        self.assertEqual(patient.organization, self.other_organization)

    def test_without_document_is_allowed(self):
        p = self.create_patient(document_type="NONE", document_number="")
        self.assertEqual(p.document_number, "")
        self.assertEqual(p.document_type, "NONE")

    def test_future_birth_date_is_rejected(self):
        with self.assertRaises(ValidationError):
            self.create_patient(birth_date=date(2100, 1, 1))

    def test_other_clinic_branch_is_rejected(self):
        patient = self.create_patient()
        with self.assertRaises(ValidationError):
            PatientBranch.objects.create(patient=patient, branch=self.other_branch)


class PatientAPITests(PatientFixtures, APITestCase):
    def setUp(self):
        self.prepare_data()
        self.url = reverse("patients:patient-list")

    def payload(self, **changes):
        data = {
            "organization": str(self.organization.pk),
            "document_type": "RUT",
            "document_number": "12.345.678-5",
            "first_name": "Ana María",
            "paternal_last_name": "Pérez",
            "maternal_last_name": "Rojas",
            "birth_date": "2000-02-15",
            "email": "ana.perez@example.test",
            "phone": "+56912345678",
            "branch_ids": [str(self.central.pk)],
        }
        data.update(changes)
        return data

    def authenticate(self, user):
        self.client.force_authenticate(user=user)

    def test_admin_can_create_multi_branch_patient(self):
        self.authenticate(self.admin)
        response = self.client.post(
            self.url,
            self.payload(branch_ids=[str(self.central.pk), str(self.north.pk)]),
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_201_CREATED, response.data)
        self.assertEqual(response.data["document_number"], "12345678-5")
        self.assertEqual(len(response.data["branches"]), 2)

    def test_reception_can_create_in_own_branch(self):
        self.authenticate(self.reception)
        response = self.client.post(self.url, self.payload(), format="json")
        self.assertEqual(response.status_code, status.HTTP_201_CREATED, response.data)

    def test_reception_cannot_create_in_other_branch(self):
        self.authenticate(self.reception)
        response = self.client.post(
            self.url,
            self.payload(branch_ids=[str(self.north.pk)]),
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)
        self.assertEqual(Patient.objects.count(), 0)

    def test_admin_cannot_assign_other_clinic_branch(self):
        self.authenticate(self.admin)
        response = self.client.post(
            self.url,
            self.payload(branch_ids=[str(self.other_branch.pk)]),
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_reception_only_sees_assigned_branch_patients(self):
        patient = self.create_patient()
        self.create_patient(
            branch=self.north,
            document_number="11.111.111-1",
            first_name="Bruno",
        )
        self.authenticate(self.reception)
        response = self.client.get(self.url)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(response.data["count"], 1)
        self.assertEqual(response.data["results"][0]["id"], str(patient.pk))

    def test_other_clinic_cannot_view_patient(self):
        patient = self.create_patient()
        self.authenticate(self.other_reception)
        response = self.client.get(
            reverse("patients:patient-detail", args=[patient.pk])
        )
        self.assertEqual(response.status_code, status.HTTP_404_NOT_FOUND)
        self.assertEqual(self.client.get(self.url).data["count"], 0)

    def test_dentist_can_read_but_not_edit_demographics(self):
        patient = self.create_patient()
        detail = reverse("patients:patient-detail", args=[patient.pk])
        self.authenticate(self.dentist)
        self.assertEqual(self.client.get(detail).status_code, 200)
        response = self.client.patch(detail, {"phone": "12345"}, format="json")
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    def test_reception_can_edit_demographics(self):
        patient = self.create_patient()
        self.authenticate(self.reception)
        response = self.client.patch(
            reverse("patients:patient-detail", args=[patient.pk]),
            {"phone": "+56998765432"},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        patient.refresh_from_db()
        self.assertEqual(patient.phone, "+56998765432")

    def test_reception_cannot_extend_branches(self):
        patient = self.create_patient()
        self.authenticate(self.reception)
        response = self.client.patch(
            reverse("patients:patient-detail", args=[patient.pk]),
            {"branch_ids": [str(self.central.pk), str(self.north.pk)]},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_403_FORBIDDEN)

    def test_admin_can_extend_branches(self):
        patient = self.create_patient()
        self.authenticate(self.admin)
        response = self.client.patch(
            reverse("patients:patient-detail", args=[patient.pk]),
            {"branch_ids": [str(self.central.pk), str(self.north.pk)]},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_200_OK, response.data)
        self.assertEqual(len(response.data["branches"]), 2)

    def test_cannot_move_patient_to_other_organization(self):
        patient = self.create_patient()
        self.authenticate(self.admin)
        response = self.client.patch(
            reverse("patients:patient-detail", args=[patient.pk]),
            {"organization": str(self.other_organization.pk)},
            format="json",
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_inactive_patient_hidden_from_reception_but_visible_to_admin(self):
        self.create_patient(is_active=False)
        self.authenticate(self.reception)
        self.assertEqual(self.client.get(self.url).data["count"], 0)
        self.authenticate(self.admin)
        self.assertEqual(self.client.get(self.url).data["count"], 1)

    def test_search_is_scoped_to_visible_patients(self):
        self.create_patient()
        self.create_patient(
            organization=self.other_organization,
            branch=self.other_branch,
            first_name="Ana María",
        )
        self.authenticate(self.reception)
        response = self.client.get(self.url, {"search": "Ana"})
        self.assertEqual(response.data["count"], 1)

    def test_delete_is_disabled(self):
        patient = self.create_patient()
        self.authenticate(self.admin)
        response = self.client.delete(
            reverse("patients:patient-detail", args=[patient.pk])
        )
        self.assertEqual(response.status_code, status.HTTP_405_METHOD_NOT_ALLOWED)

    def test_unauthenticated_cannot_list(self):
        response = self.client.get(self.url)
        self.assertIn(response.status_code, (401, 403))

    def test_invalid_branch_filter_is_rejected(self):
        self.authenticate(self.reception)
        response = self.client.get(self.url, {"branch": "invalida"})
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

    def test_patient_requires_branch_on_creation(self):
        self.authenticate(self.admin)
        response = self.client.post(
            self.url, self.payload(branch_ids=[]), format="json"
        )
        self.assertEqual(response.status_code, status.HTTP_400_BAD_REQUEST)

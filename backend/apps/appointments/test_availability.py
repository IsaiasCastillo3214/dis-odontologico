
from datetime import date, datetime, time

from django.contrib.auth import get_user_model
from django.test import override_settings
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

from .models import (
    ProfessionalSchedule,
    ProfessionalUnavailability,
)


@override_settings(TIME_ZONE="America/Santiago")
class ProfessionalAvailabilityTests(APITestCase):
    def setUp(self):
        user_model = get_user_model()

        self.dentist = user_model.objects.create_user(
            username="odontologo_agenda",
            email="odontologo.agenda@test.local",
            password="TestPassword123!",
        )

        self.other_dentist = user_model.objects.create_user(
            username="odontologo_externo",
            email="odontologo.externo@test.local",
            password="TestPassword123!",
        )

        self.reception_a = user_model.objects.create_user(
            username="recepcion_a_agenda",
            email="recepcion.a.agenda@test.local",
            password="TestPassword123!",
        )

        self.reception_b = user_model.objects.create_user(
            username="recepcion_b_agenda",
            email="recepcion.b.agenda@test.local",
            password="TestPassword123!",
        )

        self.outsider = user_model.objects.create_user(
            username="externo_agenda",
            email="externo.agenda@test.local",
            password="TestPassword123!",
        )

        self.organization_a = Organization.objects.create(
            name="Clínica A",
            legal_name="Clínica A SpA",
            tax_id="76500001-7",
        )

        self.organization_b = Organization.objects.create(
            name="Clínica B",
            legal_name="Clínica B SpA",
            tax_id="76500002-5",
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
            code="CENTRAL",
        )

        self.dentist_role = Role.objects.create(
            code="DENTIST",
            name="Odontólogo",
        )

        self.reception_role = Role.objects.create(
            code="RECEPTION",
            name="Recepción",
        )

        self._membership(
            self.dentist,
            self.organization_a,
            self.dentist_role,
        )

        self._membership(
            self.dentist,
            self.organization_b,
            self.dentist_role,
        )

        self._membership(
            self.other_dentist,
            self.organization_b,
            self.dentist_role,
        )

        self._membership(
            self.reception_a,
            self.organization_a,
            self.reception_role,
            branch=self.branch_a1,
        )

        self._membership(
            self.reception_b,
            self.organization_b,
            self.reception_role,
            branch=self.branch_b,
        )

        self.professional = Professional.objects.create(
            user=self.dentist,
            rut="12.345.678-5",
        )

        self.other_professional = Professional.objects.create(
            user=self.other_dentist,
            rut="11.111.111-1",
        )

        self.schedule = ProfessionalSchedule.objects.create(
            professional=self.professional,
            branch=self.branch_a1,
            weekday=0,
            start_time=time(9, 0),
            end_time=time(13, 0),
            valid_from=date(2027, 1, 1),
        )

        ProfessionalSchedule.objects.create(
            professional=self.professional,
            branch=self.branch_b,
            weekday=0,
            start_time=time(9, 0),
            end_time=time(13, 0),
            valid_from=date(2027, 1, 1),
        )

        self.url = reverse(
            "appointments:professional-availability"
        )

    def _membership(
        self,
        user,
        organization,
        role,
        branch=None,
    ):
        membership = Membership.objects.create(
            user=user,
            organization=organization,
            all_branches_access=branch is None,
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

    def _request(self, user=None, **overrides):
        self.client.force_authenticate(
            user=user or self.reception_a
        )

        params = {
            "branch": str(self.branch_a1.pk),
            "professional": str(self.professional.pk),
            "date": "2027-01-11",
            "duration": "30",
            "step": "15",
        }

        params.update(overrides)

        return self.client.get(self.url, params)

    def _block(
        self,
        start_hour,
        end_hour,
        *,
        branch="default",
        is_active=True,
    ):
        selected_branch = (
            self.branch_a1
            if branch == "default"
            else branch
        )

        return ProfessionalUnavailability.objects.create(
            professional=self.professional,
            organization=self.organization_a,
            branch=selected_branch,
            start_at=timezone.make_aware(
                datetime(
                    2027, 1, 11, start_hour
                )
            ),
            end_at=timezone.make_aware(
                datetime(
                    2027, 1, 11, end_hour
                )
            ),
            reason="TRAINING",
            notes="Motivo interno reservado.",
            is_active=is_active,
        )

    def test_default_schedule_generates_15_slots(self):
        response = self._request()

        self.assertEqual(
            response.status_code,
            status.HTTP_200_OK,
        )

        self.assertEqual(
            response.data["total_slots"],
            15,
        )

        self.assertEqual(
            response.data["timezone"],
            "America/Santiago",
        )

        self.assertEqual(
            response.data["slots"][0]["start_time"],
            "09:00",
        )

        self.assertEqual(
            response.data["slots"][-1]["start_time"],
            "12:30",
        )

        self.assertEqual(
            response.data["slots"][0]["start_at"],
            "2027-01-11T09:00:00-03:00",
        )

    def test_block_removes_all_overlapping_slots(self):
        self._block(10, 11)

        response = self._request()

        hours = {
            slot["start_time"]
            for slot in response.data["slots"]
        }

        self.assertEqual(
            response.data["total_slots"],
            10,
        )

        self.assertIn("09:30", hours)
        self.assertNotIn("09:45", hours)
        self.assertNotIn("10:00", hours)
        self.assertNotIn("10:45", hours)
        self.assertIn("11:00", hours)

        self.assertNotIn("reason", response.data)
        self.assertNotIn("notes", response.data)

    def test_global_block_does_not_affect_other_clinic(self):
        self._block(9, 13, branch=None)

        a_response = self._request()

        b_response = self._request(
            user=self.reception_b,
            branch=str(self.branch_b.pk),
        )

        self.assertEqual(
            a_response.data["total_slots"],
            0,
        )

        self.assertEqual(
            b_response.data["total_slots"],
            15,
        )

    def test_other_branch_block_does_not_affect_this_one(self):
        self._block(
            9,
            13,
            branch=self.branch_a2,
        )

        response = self._request()

        self.assertEqual(
            response.data["total_slots"],
            15,
        )

    def test_inactive_block_is_ignored(self):
        self._block(
            9,
            13,
            is_active=False,
        )

        self.assertEqual(
            self._request().data["total_slots"],
            15,
        )

    def test_schedule_validity_is_respected(self):
        self.schedule.valid_until = date(
            2027, 1, 10
        )
        self.schedule.save()

        self.assertEqual(
            self._request().data["total_slots"],
            0,
        )

    def test_no_schedule_on_other_weekday(self):
        response = self._request(
            date="2027-01-12"
        )

        self.assertEqual(
            response.data["total_slots"],
            0,
        )

    def test_second_shift_does_not_fill_lunch_break(self):
        self.schedule.end_time = time(11, 0)
        self.schedule.save()

        ProfessionalSchedule.objects.create(
            professional=self.professional,
            branch=self.branch_a1,
            weekday=0,
            start_time=time(14, 0),
            end_time=time(17, 0),
            valid_from=date(2027, 1, 1),
        )

        response = self._request()

        hours = {
            slot["start_time"]
            for slot in response.data["slots"]
        }

        self.assertIn("10:30", hours)
        self.assertIn("14:00", hours)
        self.assertNotIn("11:00", hours)
        self.assertNotIn("13:30", hours)

    def test_duration_and_step_are_configurable(self):
        response = self._request(
            duration="60",
            step="30",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_200_OK,
        )

        self.assertEqual(
            response.data["total_slots"],
            7,
        )

        self.assertEqual(
            response.data["slots"][1]["start_time"],
            "09:30",
        )

    def test_unauthenticated_request_is_rejected(self):
        self.client.force_authenticate(user=None)

        response = self.client.get(
            self.url,
            {
                "branch": str(self.branch_a1.pk),
                "professional": str(self.professional.pk),
                "date": "2027-01-11",
            },
        )

        self.assertIn(
            response.status_code,
            (401, 403),
        )

    def test_user_without_branch_access_gets_404(self):
        response = self._request(
            user=self.outsider
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_404_NOT_FOUND,
        )

        response = self._request(
            user=self.reception_a,
            branch=str(self.branch_b.pk),
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_404_NOT_FOUND,
        )

    def test_other_professional_gets_404(self):
        response = self._request(
            professional=str(
                self.other_professional.pk
            )
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_404_NOT_FOUND,
        )

    def test_invalid_query_parameters_are_rejected(self):
        invalid_cases = (
            {"branch": "invalido"},
            {"professional": "invalido"},
            {"date": "2027-02-30"},
            {"date": "11-01-2027"},
            {"duration": "7"},
            {"step": "0"},
        )

        for query in invalid_cases:
            with self.subTest(query=query):
                response = self._request(**query)

                self.assertEqual(
                    response.status_code,
                    status.HTTP_400_BAD_REQUEST,
                )

    def test_required_parameters_are_validated(self):
        self.client.force_authenticate(
            user=self.reception_a
        )

        response = self.client.get(self.url)

        self.assertEqual(
            response.status_code,
            status.HTTP_400_BAD_REQUEST,
        )

    def test_post_is_not_allowed(self):
        self.client.force_authenticate(
            user=self.reception_a
        )

        response = self.client.post(
            self.url,
            {},
            format="json",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_405_METHOD_NOT_ALLOWED,
        )

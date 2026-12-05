from datetime import date, time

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
    MembershipBranch,
    MembershipRole,
    Role,
)
from apps.organizations.models import (
    Branch,
    Organization,
)
from apps.professionals.models import (
    Professional,
)

from .models import ProfessionalSchedule


class ProfessionalScheduleModelTests(
    TestCase
):
    def setUp(self):
        user_model = get_user_model()

        self.dentist_user = (
            user_model.objects.create_user(
                username="dentist",
                email="dentist@test.local",
                password="TestPassword123!",
            )
        )

        self.organization = (
            Organization.objects.create(
                name="Clínica A",
                legal_name="Clínica A SpA",
                tax_id="76.400.001-1",
            )
        )

        self.branch = Branch.objects.create(
            organization=self.organization,
            name="Sucursal Central",
            code="CENTRAL",
        )

        self.role = Role.objects.create(
            code="DENTIST",
            name="Odontólogo",
        )

        membership = Membership.objects.create(
            user=self.dentist_user,
            organization=self.organization,
            all_branches_access=True,
        )

        MembershipRole.objects.create(
            membership=membership,
            role=self.role,
        )

        self.professional = (
            Professional.objects.create(
                user=self.dentist_user,
                rut="12345678-5",
            )
        )

    def test_valid_schedule_can_be_created(
        self,
    ):
        schedule = (
            ProfessionalSchedule.objects.create(
                professional=self.professional,
                branch=self.branch,
                weekday=(
                    ProfessionalSchedule
                    .Weekday
                    .MONDAY
                ),
                start_time=time(9, 0),
                end_time=time(13, 0),
                valid_from=date(
                    2026,
                    12,
                    1,
                ),
            )
        )

        self.assertIsNotNone(
            schedule.pk
        )

    def test_end_time_before_start_is_rejected(
        self,
    ):
        with self.assertRaises(
            ValidationError
        ):
            ProfessionalSchedule.objects.create(
                professional=self.professional,
                branch=self.branch,
                weekday=(
                    ProfessionalSchedule
                    .Weekday
                    .MONDAY
                ),
                start_time=time(13, 0),
                end_time=time(9, 0),
                valid_from=date(
                    2026,
                    12,
                    1,
                ),
            )

    def test_overlapping_schedule_is_rejected(
        self,
    ):
        ProfessionalSchedule.objects.create(
            professional=self.professional,
            branch=self.branch,
            weekday=(
                ProfessionalSchedule
                .Weekday
                .MONDAY
            ),
            start_time=time(9, 0),
            end_time=time(13, 0),
            valid_from=date(
                2026,
                12,
                1,
            ),
        )

        with self.assertRaises(
            ValidationError
        ):
            ProfessionalSchedule.objects.create(
                professional=self.professional,
                branch=self.branch,
                weekday=(
                    ProfessionalSchedule
                    .Weekday
                    .MONDAY
                ),
                start_time=time(12, 0),
                end_time=time(15, 0),
                valid_from=date(
                    2026,
                    12,
                    1,
                ),
            )

    def test_non_overlapping_schedule_is_allowed(
        self,
    ):
        ProfessionalSchedule.objects.create(
            professional=self.professional,
            branch=self.branch,
            weekday=(
                ProfessionalSchedule
                .Weekday
                .MONDAY
            ),
            start_time=time(9, 0),
            end_time=time(13, 0),
            valid_from=date(
                2026,
                12,
                1,
            ),
        )

        schedule = (
            ProfessionalSchedule.objects.create(
                professional=self.professional,
                branch=self.branch,
                weekday=(
                    ProfessionalSchedule
                    .Weekday
                    .MONDAY
                ),
                start_time=time(14, 0),
                end_time=time(18, 0),
                valid_from=date(
                    2026,
                    12,
                    1,
                ),
            )
        )

        self.assertIsNotNone(
            schedule.pk
        )


class ProfessionalScheduleAPITests(
    APITestCase
):
    def setUp(self):
        user_model = get_user_model()

        self.admin = (
            user_model.objects.create_user(
                username="admin",
                email="admin@test.local",
                password="TestPassword123!",
            )
        )

        self.reception = (
            user_model.objects.create_user(
                username="reception",
                email="reception@test.local",
                password="TestPassword123!",
            )
        )

        self.dentist_user = (
            user_model.objects.create_user(
                username="dentist",
                email="dentist@test.local",
                password="TestPassword123!",
            )
        )

        self.organization = (
            Organization.objects.create(
                name="Clínica A",
                legal_name="Clínica A SpA",
                tax_id="76.400.002-2",
            )
        )

        self.branch = Branch.objects.create(
            organization=self.organization,
            name="Sucursal Central",
            code="CENTRAL",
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
            self.admin,
            self.admin_role,
        )

        self._create_membership(
            self.reception,
            self.reception_role,
        )

        self._create_membership(
            self.dentist_user,
            self.dentist_role,
        )

        self.professional = (
            Professional.objects.create(
                user=self.dentist_user,
                rut="12345678-5",
            )
        )

    def _create_membership(
        self,
        user,
        role,
    ):
        membership = Membership.objects.create(
            user=user,
            organization=self.organization,
            all_branches_access=False,
        )

        MembershipRole.objects.create(
            membership=membership,
            role=role,
        )

        MembershipBranch.objects.create(
            membership=membership,
            branch=self.branch,
        )

        return membership

    def test_admin_can_create_schedule(
        self,
    ):
        self.client.force_authenticate(
            user=self.admin
        )

        payload = {
            "professional": str(
                self.professional.pk
            ),
            "branch": str(
                self.branch.pk
            ),
            "weekday": 0,
            "start_time": "09:00:00",
            "end_time": "13:00:00",
            "valid_from": "2026-12-01",
            "valid_until": None,
            "is_active": True,
        }

        response = self.client.post(
            reverse(
                "appointments:schedule-list"
            ),
            payload,
            format="json",
        )

        self.assertEqual(
            response.status_code,
            status.HTTP_201_CREATED,
        )

    def test_reception_can_view_schedule(
        self,
    ):
        schedule = (
            ProfessionalSchedule.objects.create(
                professional=self.professional,
                branch=self.branch,
                weekday=0,
                start_time=time(9, 0),
                end_time=time(13, 0),
                valid_from=date(
                    2026,
                    12,
                    1,
                ),
            )
        )

        self.client.force_authenticate(
            user=self.reception
        )

        response = self.client.get(
            reverse(
                "appointments:schedule-list"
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
            str(schedule.pk),
            returned_ids,
        )
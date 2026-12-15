from datetime import date, datetime, time
from zoneinfo import ZoneInfo

from django.contrib.auth import get_user_model
from django.db import IntegrityError, transaction
from django.test import TestCase
from django.urls import reverse
from rest_framework import status
from rest_framework.test import APITestCase

from apps.accounts.models import Membership, MembershipBranch, MembershipRole, Role
from apps.appointments.models import ProfessionalSchedule, ProfessionalUnavailability
from apps.organizations.models import Branch, Organization
from apps.patients.models import Patient, PatientBranch
from apps.professionals.models import Professional

from .models import Appointment


TZ = ZoneInfo("America/Santiago")
BOOKING_DATE = date(2030, 1, 7)  # Lunes


def dt(hour, minute=0):
    return datetime(2030, 1, 7, hour, minute, tzinfo=TZ)


class BookingFixtures:
    def setUp(self):
        User = get_user_model()
        self.admin = User.objects.create_user(
            username="book_admin", email="book.admin@test.local", password="Password123!",
        )
        self.reception = User.objects.create_user(
            username="book_reception", email="book.reception@test.local", password="Password123!",
        )
        self.reception_b = User.objects.create_user(
            username="book_reception_b", email="book.reception.b@test.local", password="Password123!",
        )
        self.dentist_user = User.objects.create_user(
            username="book_dentist", email="book.dentist@test.local", password="Password123!",
        )
        self.outsider = User.objects.create_user(
            username="book_outsider", email="book.outsider@test.local", password="Password123!",
        )

        self.org_a = Organization.objects.create(name="A", tax_id="76590901-1")
        self.org_b = Organization.objects.create(name="B", tax_id="76590902-2")
        self.branch_a = Branch.objects.create(
            organization=self.org_a, name="Central A", code="CENTRAL",
        )
        self.branch_b = Branch.objects.create(
            organization=self.org_b, name="Central B", code="CENTRAL",
        )
        self.role_admin = Role.objects.create(code="ADMIN", name="Administrador")
        self.role_reception = Role.objects.create(code="RECEPTION", name="Recepción")
        self.role_dentist = Role.objects.create(code="DENTIST", name="Odontólogo")

        self._membership(self.admin, self.org_a, self.role_admin)
        self._membership(self.reception, self.org_a, self.role_reception, self.branch_a)
        self._membership(self.reception_b, self.org_b, self.role_reception, self.branch_b)
        self._membership(self.dentist_user, self.org_a, self.role_dentist)
        self._membership(self.dentist_user, self.org_b, self.role_dentist)

        self.professional = Professional.objects.create(
            user=self.dentist_user, rut="12.345.678-5",
        )
        self.patient_a = Patient.objects.create(
            organization=self.org_a, document_type="NONE", document_number="",
            first_name="Paciente", paternal_last_name="A",
        )
        self.patient_b = Patient.objects.create(
            organization=self.org_b, document_type="NONE", document_number="",
            first_name="Paciente", paternal_last_name="B",
        )
        PatientBranch.objects.create(patient=self.patient_a, branch=self.branch_a)
        PatientBranch.objects.create(patient=self.patient_b, branch=self.branch_b)

        for branch in (self.branch_a, self.branch_b):
            ProfessionalSchedule.objects.create(
                professional=self.professional,
                branch=branch,
                weekday=0,
                start_time=time(9, 0),
                end_time=time(13, 0),
                valid_from=date(2030, 1, 1),
            )

        self.list_url = reverse("bookings:booking-list")

    def _membership(self, user, org, role, branch=None):
        membership = Membership.objects.create(
            user=user, organization=org, all_branches_access=branch is None,
        )
        MembershipRole.objects.create(membership=membership, role=role)
        if branch:
            MembershipBranch.objects.create(membership=membership, branch=branch)

    def payload(self, **changes):
        data = {
            "patient": str(self.patient_a.pk),
            "professional": str(self.professional.pk),
            "branch": str(self.branch_a.pk),
            "start_at": dt(9).isoformat(),
            "end_at": dt(9, 30).isoformat(),
            "administrative_note": "Primera consulta.",
        }
        data.update(changes)
        return data

    def create(self, *, user=None, **changes):
        self.client.force_authenticate(user=user or self.reception)
        return self.client.post(self.list_url, self.payload(**changes), format="json")

    def detail(self, pk):
        return reverse("bookings:booking-detail", args=[pk])

    def confirm(self, pk):
        return reverse("bookings:booking-confirm", args=[pk])

    def cancel(self, pk):
        return reverse("bookings:booking-cancel", args=[pk])

    def availability(self):
        return self.client.get(
            reverse("appointments:professional-availability"),
            {
                "branch": str(self.branch_a.pk),
                "professional": str(self.professional.pk),
                "date": BOOKING_DATE.isoformat(),
                "duration": 30,
                "step": 15,
            },
        )


class AppointmentAPITests(BookingFixtures, APITestCase):
    def test_reception_can_create_booking(self):
        response = self.create()
        self.assertEqual(response.status_code, status.HTTP_201_CREATED, response.data)
        self.assertEqual(response.data["status"], "SCHEDULED")
        self.assertEqual(Appointment.objects.count(), 1)

    def test_admin_can_create_booking(self):
        response = self.create(user=self.admin)
        self.assertEqual(response.status_code, 201, response.data)

    def test_outsider_cannot_create_booking(self):
        response = self.create(user=self.outsider)
        self.assertEqual(response.status_code, 403)
        self.assertEqual(Appointment.objects.count(), 0)

    def test_dentist_cannot_create_booking(self):
        response = self.create(user=self.dentist_user)
        self.assertEqual(response.status_code, 403)

    def test_double_booking_rejected(self):
        self.assertEqual(self.create().status_code, 201)
        response = self.create(start_at=dt(9, 15).isoformat(), end_at=dt(9, 45).isoformat())
        self.assertEqual(response.status_code, 400)
        self.assertEqual(Appointment.objects.count(), 1)

    def test_back_to_back_allowed(self):
        self.assertEqual(self.create().status_code, 201)
        response = self.create(start_at=dt(9, 30).isoformat(), end_at=dt(10).isoformat())
        self.assertEqual(response.status_code, 201, response.data)
        self.assertEqual(Appointment.objects.count(), 2)

    def test_booking_in_other_clinic_conflicts(self):
        self.assertEqual(self.create().status_code, 201)
        response = self.create(
            user=self.reception_b,
            branch=str(self.branch_b.pk),
            patient=str(self.patient_b.pk),
        )
        self.assertEqual(response.status_code, 400, response.data)

    def test_patient_from_other_clinic_rejected(self):
        response = self.create(patient=str(self.patient_b.pk))
        self.assertEqual(response.status_code, 400)

    def test_absence_rejects_booking(self):
        ProfessionalUnavailability.objects.create(
            professional=self.professional,
            organization=self.org_a,
            branch=self.branch_a,
            start_at=dt(9),
            end_at=dt(10),
        )
        response = self.create()
        self.assertEqual(response.status_code, 400)

    def test_booking_appears_as_occupied_in_availability(self):
        self.client.force_authenticate(user=self.reception)
        self.assertEqual(self.availability().data["total_slots"], 15)
        self.assertEqual(self.create().status_code, 201)
        result = self.availability()
        self.assertEqual(result.data["total_slots"], 13)
        self.assertNotIn(
            "09:00",
            {slot["start_time"] for slot in result.data["slots"]},
        )

    def test_cancel_releases_slot_without_deleting_history(self):
        created = self.create()
        self.assertEqual(created.status_code, 201)
        cancelled = self.client.post(
            self.cancel(created.data["id"]),
            {"cancellation_reason": "Solicitado por paciente."},
            format="json",
        )
        self.assertEqual(cancelled.status_code, 200, cancelled.data)
        self.assertEqual(cancelled.data["status"], "CANCELLED")
        self.assertEqual(Appointment.objects.count(), 1)
        self.assertEqual(self.availability().data["total_slots"], 15)

    def test_can_reschedule_booking(self):
        created = self.create()
        response = self.client.patch(
            self.detail(created.data["id"]),
            {"start_at": dt(11).isoformat(), "end_at": dt(11, 30).isoformat()},
            format="json",
        )
        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(response.data["start_at"][:16], "2030-01-07T11:00")

    def test_cannot_reschedule_cancelled_booking(self):
        created = self.create()
        self.client.post(self.cancel(created.data["id"]), {}, format="json")
        response = self.client.patch(
            self.detail(created.data["id"]),
            {"start_at": dt(11).isoformat(), "end_at": dt(11, 30).isoformat()},
            format="json",
        )
        self.assertEqual(response.status_code, 400)

    def test_can_confirm_then_cancel(self):
        created = self.create()
        confirmed = self.client.post(self.confirm(created.data["id"]), {}, format="json")
        self.assertEqual(confirmed.status_code, 200)
        self.assertEqual(confirmed.data["status"], "CONFIRMED")
        cancelled = self.client.post(self.cancel(created.data["id"]), {}, format="json")
        self.assertEqual(cancelled.status_code, 200)

    def test_invalid_duration_rejected(self):
        response = self.create(end_at=dt(9, 20).isoformat())
        self.assertEqual(response.status_code, 400)

    def test_unavailable_clinic_is_invisible(self):
        created = self.create(
            user=self.reception_b,
            branch=str(self.branch_b.pk),
            patient=str(self.patient_b.pk),
        )
        self.assertEqual(created.status_code, 201, created.data)
        self.client.force_authenticate(user=self.reception)
        listing = self.client.get(self.list_url)
        self.assertEqual(listing.status_code, 200)
        self.assertEqual(listing.data["count"], 0)
        detail = self.client.get(self.detail(created.data["id"]))
        self.assertEqual(detail.status_code, 404)

    def test_dentist_can_read_own_booking_only(self):
        created = self.create()
        self.client.force_authenticate(user=self.dentist_user)
        listing = self.client.get(self.list_url)
        self.assertEqual(listing.status_code, 200)
        self.assertEqual(listing.data["count"], 1)
        self.assertEqual(listing.data["results"][0]["id"], created.data["id"])
        rejected = self.client.post(self.cancel(created.data["id"]), {}, format="json")
        self.assertEqual(rejected.status_code, 403)

    def test_inactive_patient_branch_rejected(self):
        PatientBranch.objects.filter(patient=self.patient_a, branch=self.branch_a).update(is_active=False)
        response = self.create()
        self.assertEqual(response.status_code, 400)


class AppointmentDatabaseConstraintTests(BookingFixtures, TestCase):
    def test_postgres_exclusion_rejects_direct_overlap_across_branches(self):
        Appointment.objects.create(
            patient=self.patient_a, professional=self.professional,
            branch=self.branch_a, start_at=dt(9), end_at=dt(9, 30),
            created_by=self.reception,
        )
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                Appointment.objects.create(
                    patient=self.patient_b, professional=self.professional,
                    branch=self.branch_b, start_at=dt(9, 15), end_at=dt(9, 45),
                    created_by=self.reception_b,
                )

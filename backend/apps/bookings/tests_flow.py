"""Pruebas operativas de Agenda 3.0 (se ejecutan en PostgreSQL)."""
from unittest.mock import patch

from django.urls import reverse
from rest_framework.test import APITestCase

from .models import Appointment, AppointmentStatusEvent
from .tests import BookingFixtures, dt


class DailyCareFlowTests(BookingFixtures, APITestCase):
    def transition(self, pk, target, user=None, at=None):
        self.client.force_authenticate(user=user or self.reception)
        with patch("apps.bookings.services.timezone.now", return_value=at or dt(9, 15)):
            return self.client.post(
                reverse("bookings:booking-transition", args=[pk]),
                {"status": target}, format="json",
            )

    def test_arrival_waiting_care_completion_and_audit(self):
        created = self.create()
        self.assertEqual(created.status_code, 201, created.data)
        pk = created.data["id"]
        self.assertEqual(self.transition(pk, "ARRIVED").status_code, 200)
        self.assertEqual(self.transition(pk, "WAITING").status_code, 200)
        self.assertEqual(self.transition(pk, "IN_PROGRESS", self.dentist_user).status_code, 200)
        completed = self.transition(pk, "COMPLETED", self.dentist_user)
        self.assertEqual(completed.status_code, 200, completed.data)
        self.assertEqual(completed.data["status"], "COMPLETED")
        self.assertIsNotNone(completed.data["arrived_at"])
        self.assertIsNotNone(completed.data["waiting_at"])
        self.assertIsNotNone(completed.data["started_at"])
        self.assertIsNotNone(completed.data["completed_at"])
        self.assertEqual(AppointmentStatusEvent.objects.filter(appointment_id=pk).count(), 5)
        self.client.force_authenticate(user=self.reception)
        self.assertEqual(self.availability().data["total_slots"], 13)
        rejected = self.client.patch(
            self.detail(pk),
            {"start_at": dt(11).isoformat(), "end_at": dt(11, 30).isoformat()},
            format="json",
        )
        self.assertEqual(rejected.status_code, 400)

    def test_reception_cannot_start_or_complete_clinical_care(self):
        pk = self.create().data["id"]
        self.assertEqual(self.transition(pk, "ARRIVED").status_code, 200)
        self.assertEqual(self.transition(pk, "IN_PROGRESS").status_code, 403)
        self.assertEqual(self.transition(pk, "IN_PROGRESS", self.dentist_user).status_code, 200)
        self.assertEqual(self.transition(pk, "COMPLETED").status_code, 403)
        self.assertEqual(self.transition(pk, "COMPLETED", self.dentist_user).status_code, 200)

    def test_no_show_releases_schedule_and_is_terminal(self):
        pk = self.create().data["id"]
        absent = self.transition(pk, "NO_SHOW")
        self.assertEqual(absent.status_code, 200, absent.data)
        self.assertEqual(absent.data["status"], "NO_SHOW")
        self.assertIsNotNone(absent.data["no_show_at"])
        self.assertEqual(self.availability().data["total_slots"], 15)
        self.assertEqual(self.transition(pk, "ARRIVED").status_code, 400)
        self.client.force_authenticate(user=self.reception)
        self.assertEqual(self.client.post(self.cancel(pk), {}, format="json").status_code, 400)

    def test_unauthorized_clinic_cannot_access_transition_or_history(self):
        pk = self.create().data["id"]
        self.client.force_authenticate(user=self.reception_b)
        self.assertEqual(
            self.client.get(reverse("bookings:booking-history", args=[pk])).status_code,
            404,
        )
        self.assertEqual(self.transition(pk, "ARRIVED", self.reception_b).status_code, 404)
        self.assertEqual(Appointment.objects.get(pk=pk).status, "SCHEDULED")

    def test_invalid_transitions_and_history_for_owner(self):
        pk = self.create().data["id"]
        self.assertEqual(self.transition(pk, "WAITING").status_code, 400)
        self.assertEqual(self.transition(pk, "COMPLETED", self.dentist_user).status_code, 400)
        self.assertEqual(self.transition(pk, "ARRIVED").status_code, 200)
        self.assertEqual(self.transition(pk, "ARRIVED").status_code, 400)
        self.client.force_authenticate(user=self.reception)
        history = self.client.get(reverse("bookings:booking-history", args=[pk]))
        self.assertEqual(history.status_code, 200)
        self.assertEqual([x["to_status"] for x in history.data], ["SCHEDULED", "ARRIVED"])

    def test_cannot_register_arrival_on_future_appointment(self):
        pk = self.create().data["id"]
        from datetime import datetime
        from zoneinfo import ZoneInfo
        response = self.transition(pk, "ARRIVED", at=datetime(2026, 12, 15, tzinfo=ZoneInfo("America/Santiago")))
        self.assertEqual(response.status_code, 400)

    def test_no_show_not_before_appointment_starts(self):
        pk = self.create().data["id"]
        self.assertEqual(self.transition(pk, "NO_SHOW", at=dt(8, 30)).status_code, 400)

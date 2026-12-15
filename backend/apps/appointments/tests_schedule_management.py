"""Pruebas unitarias del contrato de la API de horarios (sin base de datos)."""
from datetime import date, time
from django.test import SimpleTestCase
from rest_framework.exceptions import ValidationError

from .schedule_management_api import _date, _time, _overlap, _is_intersecting_period, _block_reason_choices
from apps.appointments.models import ProfessionalUnavailability


class ScheduleManagementValidationTests(SimpleTestCase):
    def test_valid_dates_and_times(self):
        self.assertEqual(_date('2027-01-11', 'valid_from'), date(2027, 1, 11))
        self.assertEqual(_time('09:30', 'start_time'), time(9, 30))

    def test_invalid_date_rejected(self):
        with self.assertRaises(ValidationError):
            _date('2027-02-31', 'valid_from')

    def test_invalid_time_rejected(self):
        with self.assertRaises(ValidationError):
            _time('25:00', 'start_time')

    def test_overlapping_intervals_are_detected(self):
        self.assertTrue(_overlap(time(9), time(13), time(12), time(15)))
        self.assertFalse(_overlap(time(9), time(13), time(13), time(17)))

    def test_overlapping_validity_periods(self):
        self.assertTrue(_is_intersecting_period(date(2027,1,1), None, date(2027,1,11), date(2027,1,11)))
        self.assertFalse(_is_intersecting_period(date(2027,1,1), date(2027,1,10), date(2027,1,11), None))


class BlockReasonChoicesTests(SimpleTestCase):
    def test_choices_match_model_exactly(self):
        values = _block_reason_choices()
        expected = [
            {'value': str(value), 'label': str(label)}
            for value, label in ProfessionalUnavailability._meta.get_field('reason').flatchoices
            if value is not None and str(value) != ''
        ]
        self.assertEqual(values, expected)


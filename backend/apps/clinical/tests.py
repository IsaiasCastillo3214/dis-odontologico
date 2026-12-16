"""Pruebas de permisos, datos clínicos y trazabilidad (PostgreSQL de pruebas)."""
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from django.contrib.auth import get_user_model
from rest_framework.test import APITestCase
from django.urls import reverse

from apps.accounts.models import Membership, MembershipBranch, MembershipRole, Role
from apps.organizations.models import Branch, Organization
from apps.patients.models import Patient, PatientBranch
from apps.professionals.models import Professional
from apps.bookings.models import Appointment
from .models import ClinicalHistory, ClinicalHistoryRevision, ClinicalNote, ClinicalNoteAmendment


class ClinicalAPITests(APITestCase):
    def setUp(self):
        User = get_user_model()
        self.dentist = User.objects.create_user(username='clinical_dentist', email='clin_d@test.local', password='Test123!')
        self.reception = User.objects.create_user(username='clinical_reception', email='clin_r@test.local', password='Test123!')
        self.admin = User.objects.create_user(username='clinical_admin', email='clin_a@test.local', password='Test123!')
        self.other = User.objects.create_user(username='clinical_other', email='clin_o@test.local', password='Test123!')
        self.super = User.objects.create_superuser(username='clinical_super', email='clin_s@test.local', password='Test123!')
        self.org = Organization.objects.create(name='Pruebas clínicas A', tax_id='99000111-1')
        self.other_org = Organization.objects.create(name='Pruebas clínicas B', tax_id='99000112-2')
        self.branch = Branch.objects.create(organization=self.org, name='Sucursal A', code='C1')
        self.other_branch = Branch.objects.create(organization=self.other_org, name='Sucursal B', code='C2')
        r_dentist = Role.objects.create(code='DENTIST', name='Odontólogo')
        r_reception = Role.objects.create(code='RECEPTION', name='Recepción')
        r_admin = Role.objects.create(code='ADMIN', name='Administración')
        self._add_membership(self.dentist, self.org, r_dentist, self.branch)
        self._add_membership(self.reception, self.org, r_reception, self.branch)
        self._add_membership(self.admin, self.org, r_admin, self.branch)
        self._add_membership(self.other, self.other_org, r_reception, self.other_branch)
        self.professional = Professional.objects.create(user=self.dentist, rut='12.345.678-5')
        self.patient = Patient.objects.create(organization=self.org, document_type='NONE', document_number='', first_name='Paciente', paternal_last_name='Ejemplo')
        self.not_assigned = Patient.objects.create(organization=self.org, document_type='NONE', document_number='', first_name='Paciente', paternal_last_name='No asignado')
        self.foreign_patient = Patient.objects.create(organization=self.other_org, document_type='NONE', document_number='', first_name='Paciente', paternal_last_name='Ajeno')
        PatientBranch.objects.create(patient=self.patient, branch=self.branch)
        PatientBranch.objects.create(patient=self.not_assigned, branch=self.branch)
        PatientBranch.objects.create(patient=self.foreign_patient, branch=self.other_branch)
        dt = datetime(2027, 1, 11, 9, tzinfo=ZoneInfo('America/Santiago'))
        self.appointment = Appointment.objects.create(
            branch=self.branch, patient=self.patient, professional=self.professional,
            created_by=self.reception, start_at=dt, end_at=dt+timedelta(minutes=30),
            status='IN_PROGRESS',
        )
        self.history_url = reverse('clinical:history', args=[self.patient.pk])
        self.notes_url = reverse('clinical:notes', args=[self.patient.pk])

    def _add_membership(self, user, org, role, branch):
        m = Membership.objects.create(user=user, organization=org, all_branches_access=False)
        MembershipRole.objects.create(membership=m, role=role)
        MembershipBranch.objects.create(membership=m, branch=branch)

    def _get(self, url, user, branch=None):
        self.client.force_authenticate(user=user)
        return self.client.get(url, {'branch': str((branch or self.branch).pk)})

    def _patch(self, url, user, data):
        self.client.force_authenticate(user=user)
        return self.client.patch(url + f'?branch={self.branch.pk}', data, format='json')

    def _post(self, url, user, data, branch=None):
        self.client.force_authenticate(user=user)
        return self.client.post(url + f'?branch={(branch or self.branch).pk}', data, format='json')

    def test_dentist_can_read_assigned_patient(self):
        response = self._get(self.history_url, self.dentist)
        self.assertEqual(response.status_code, 200, response.data)
        self.assertIsNone(response.data['id'])

    def test_administrative_roles_have_no_clinical_access(self):
        for user in (self.reception, self.admin, self.other):
            self.assertEqual(self._get(self.history_url, user).status_code, 404)
            self.assertEqual(self._patch(self.history_url, user, {'allergies': 'Dato sensible', 'expected_updated_at': None}).status_code, 404)
        self.assertFalse(ClinicalHistory.objects.exists())

    def test_dentist_cannot_read_unassigned_patient_or_other_clinic(self):
        for patient in (self.not_assigned, self.foreign_patient):
            self.assertEqual(self._get(reverse('clinical:history', args=[patient.pk]), self.dentist).status_code, 404)

    def test_history_revision_and_optimistic_lock(self):
        first = self._patch(self.history_url, self.dentist, {'allergies': 'Antecedente de prueba', 'expected_updated_at': None})
        self.assertEqual(first.status_code, 200, first.data)
        self.assertEqual(ClinicalHistoryRevision.objects.count(), 1)
        stale = self._patch(self.history_url, self.dentist, {'medications': 'Dato cambiado', 'expected_updated_at': None})
        self.assertEqual(stale.status_code, 409)
        good = self._patch(self.history_url, self.dentist, {'medications': 'Dato registrado', 'expected_updated_at': first.data['updated_at']})
        self.assertEqual(good.status_code, 200, good.data)
        self.assertEqual(ClinicalHistoryRevision.objects.count(), 2)
        self.assertEqual(ClinicalHistory.objects.get(patient=self.patient).allergies, 'Antecedente de prueba')
        audit = self._get(reverse('clinical:audit', args=[self.patient.pk]), self.dentist)
        self.assertEqual(audit.status_code, 200)
        self.assertEqual(audit.data[0]['changed_fields'], ['medications'])
        self.assertNotIn('previous_values', audit.data[0])

    def test_note_requires_own_in_progress_or_completed_appointment(self):
        note = self._post(self.notes_url, self.dentist, {'appointment': str(self.appointment.pk), 'content': 'Evolución de prueba.'})
        self.assertEqual(note.status_code, 201, note.data)
        self.assertEqual(ClinicalNote.objects.count(), 1)
        self.appointment.status = 'CONFIRMED'
        self.appointment.save(update_fields=['status'])
        denied = self._post(self.notes_url, self.dentist, {'appointment': str(self.appointment.pk), 'content': 'No autorizada.'})
        self.assertEqual(denied.status_code, 400)
        self.assertEqual(ClinicalNote.objects.count(), 1)

    def test_note_is_append_only_and_can_be_amended(self):
        note = self._post(self.notes_url, self.dentist, {'appointment': str(self.appointment.pk), 'content': 'Evolución original.'})
        self.assertEqual(note.status_code, 201)
        amend_url = reverse('clinical:amendment', args=[note.data['id']])
        amended = self._post(amend_url, self.dentist, {'reason': 'Corrección de transcripción', 'correction': 'Rectificación explícita.'})
        self.assertEqual(amended.status_code, 201, amended.data)
        self.assertEqual(ClinicalNoteAmendment.objects.count(), 1)
        self.assertEqual(ClinicalNote.objects.get(pk=note.data['id']).content, 'Evolución original.')
        self.assertEqual(self._get(self.notes_url, self.dentist).data[0]['amendments'][0]['correction'], 'Rectificación explícita.')
        # No existe PATCH para reescribir evoluciones.
        self.client.force_authenticate(user=self.dentist)
        rewrite = self.client.patch(self.notes_url+f'?branch={self.branch.pk}', {'content': 'Reemplazo'}, format='json')
        self.assertEqual(rewrite.status_code, 405)

    def test_branch_scoped_amendments_and_missing_branch(self):
        note = self._post(self.notes_url, self.dentist, {'appointment': str(self.appointment.pk), 'content': 'Nota A'})
        url = reverse('clinical:amendment', args=[note.data['id']])
        self.assertEqual(self._post(url, self.other, {'reason': 'Intento', 'correction': 'Cambio'}, self.other_branch).status_code, 404)
        self.assertEqual(self._post(url, self.reception, {'reason': 'Intento', 'correction': 'Cambio'}).status_code, 404)
        self.assertEqual(ClinicalNoteAmendment.objects.count(), 0)
        self.client.force_authenticate(user=self.dentist)
        self.assertEqual(self.client.get(self.history_url).status_code, 400)

    def test_eligible_list_is_not_patient_directory(self):
        result = self._get(reverse('clinical:eligible-patients'), self.dentist)
        self.assertEqual(result.status_code, 200)
        self.assertEqual([p['id'] for p in result.data], [str(self.patient.pk)])
        self.assertEqual(self._get(reverse('clinical:eligible-patients'), self.reception).status_code, 404)
        self.assertEqual(len(self._get(reverse('clinical:eligible-patients'), self.super).data), 2)

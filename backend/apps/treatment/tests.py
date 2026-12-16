"""Pruebas de diagnóstico, planificación, integridad, seguridad y auditoría."""
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from django.contrib.auth import get_user_model
from django.urls import reverse
from rest_framework.test import APITestCase

from apps.accounts.models import Membership, MembershipBranch, MembershipRole, Role
from apps.organizations.models import Organization, Branch
from apps.patients.models import Patient, PatientBranch
from apps.professionals.models import Professional
from apps.bookings.models import Appointment
from apps.odontogram.models import DentalChart, DentalChartEvent
from .models import Diagnosis, DiagnosisEvent, TreatmentPlan, TreatmentItem, TreatmentEvent


class TreatmentTests(APITestCase):
    def setUp(self):
        User = get_user_model()
        self.dentist = User.objects.create_user(username='tx_dentist', email='txd@test.local', password='Test123!')
        self.reception = User.objects.create_user(username='tx_reception', email='txr@test.local', password='Test123!')
        self.outsider = User.objects.create_user(username='tx_outsider', email='txo@test.local', password='Test123!')
        self.other_dentist = User.objects.create_user(username='tx_other_dentist', email='txod@test.local', password='Test123!')
        self.org = Organization.objects.create(name='Clínica tratamientos A', tax_id='99111000-1')
        self.other_org = Organization.objects.create(name='Clínica tratamientos B', tax_id='99111000-2')
        self.branch = Branch.objects.create(organization=self.org, name='Central', code='TXA')
        self.other_branch = Branch.objects.create(organization=self.other_org, name='Externa', code='TXB')
        dentist_role = Role.objects.create(code='DENTIST', name='Odontólogo')
        reception_role = Role.objects.create(code='RECEPTION', name='Recepción')
        self._membership(self.dentist, self.org, self.branch, dentist_role)
        self._membership(self.reception, self.org, self.branch, reception_role)
        self._membership(self.outsider, self.other_org, self.other_branch, dentist_role)
        self._membership(self.other_dentist, self.org, self.branch, dentist_role)
        self.prof = Professional.objects.create(user=self.dentist, rut='12.345.678-5')
        self.other_prof = Professional.objects.create(user=self.other_dentist, rut='12.345.679-3')
        self.patient = Patient.objects.create(organization=self.org, document_type='NONE', document_number='',
                                               first_name='Prueba', paternal_last_name='Tratamiento')
        self.other_patient = Patient.objects.create(organization=self.org, document_type='NONE', document_number='',
                                                     first_name='Sin', paternal_last_name='Asignación')
        self.foreign_patient = Patient.objects.create(organization=self.other_org, document_type='NONE', document_number='',
                                                       first_name='Paciente', paternal_last_name='Externo')
        for p, b in ((self.patient, self.branch), (self.other_patient, self.branch),
                     (self.foreign_patient, self.other_branch)):
            PatientBranch.objects.create(patient=p, branch=b)
        dt = datetime(2027, 1, 11, 9, tzinfo=ZoneInfo('America/Santiago'))
        self.appointment = Appointment.objects.create(branch=self.branch, patient=self.patient,
                                                       professional=self.prof, created_by=self.reception,
                                                       start_at=dt, end_at=dt + timedelta(minutes=30), status='IN_PROGRESS')
        self.url = reverse('treatment:overview', args=[self.patient.pk])

    def _membership(self, user, org, branch, role):
        membership = Membership.objects.create(user=user, organization=org, all_branches_access=False)
        MembershipRole.objects.create(membership=membership, role=role)
        MembershipBranch.objects.create(membership=membership, branch=branch)

    def request(self, method, name, data=None, *, user=None, patient=None, ids=(), branch=None):
        self.client.force_authenticate(user=user or self.dentist)
        path = reverse('treatment:' + name, args=[patient or self.patient.pk, *ids])
        query = f'?branch={branch or self.branch.pk}'
        if method == 'get':
            return self.client.get(path + query)
        return self.client.post(path + query, data or {}, format='json')

    def _diagnose(self, **kw):
        data = {'label': 'Caries dentinaria, diagnóstico de prueba', 'tooth_code': '11',
                'note': 'Evaluación ficticia para pruebas'}
        data.update(kw)
        return self.request('post', 'diagnoses', data)

    def _plan(self):
        return self.request('post', 'plans', {
            'title': 'Plan integral de prueba', 'objective': 'Restituir función mediante tratamiento de prueba.'
        })

    def _item(self, plan_id, version, **kw):
        data = {'description': 'Restauración directa de prueba', 'tooth_code': '11',
                'priority': 'ROUTINE', 'estimated_sessions': 2, 'expected_version': version}
        data.update(kw)
        return self.request('post', 'items', data, ids=(plan_id,))

    def test_empty_overview_and_access_no_cache(self):
        r = self.request('get', 'overview')
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.data['diagnoses'], [])
        self.assertEqual(r.data['plans'], [])
        self.assertIn('no-store', r['Cache-Control'])

    def test_administrative_user_has_no_clinical_access(self):
        for name in ('overview', 'diagnoses', 'plans'):
            self.assertEqual(self.request('get' if name == 'overview' else 'post', name,
                                          user=self.reception).status_code, 404)
        self.assertFalse(Diagnosis.objects.exists())

    def test_foreign_clinic_and_unassigned_patient_hidden(self):
        for patient in (self.other_patient, self.foreign_patient):
            self.assertEqual(self.request('get', 'overview', patient=patient.pk).status_code, 404)
        self.assertEqual(self.request('get', 'overview', user=self.outsider).status_code, 404)
        self.assertEqual(self.request('get', 'overview', user=self.other_dentist).status_code, 404)

    def test_requires_branch_and_rejects_unknown_keys(self):
        self.client.force_authenticate(user=self.dentist)
        self.assertEqual(self.client.get(self.url).status_code, 400)
        self.assertEqual(self._diagnose(extra='invalid').status_code, 400)

    def test_diagnosis_is_audited_and_can_be_resolved(self):
        r = self._diagnose()
        self.assertEqual(r.status_code, 201, r.data)
        diagnosis_id = r.data['diagnoses'][0]['id']
        self.assertEqual(DiagnosisEvent.objects.count(), 1)
        closed = self.request('post', 'diagnosis-status', {'status': 'RESOLVED', 'reason': 'Se confirmó resolución durante evaluación.'}, ids=(diagnosis_id,))
        self.assertEqual(closed.status_code, 200, closed.data)
        self.assertEqual(closed.data['diagnoses'][0]['status'], 'RESOLVED')
        self.assertEqual(DiagnosisEvent.objects.count(), 2)
        self.assertEqual(Diagnosis.objects.get(pk=diagnosis_id).label, 'Caries dentinaria, diagnóstico de prueba')
        self.assertEqual(self.request('post', 'diagnosis-status', {'status': 'RESOLVED', 'reason': 'Otra vez no procede'}, ids=(diagnosis_id,)).status_code, 400)

    def test_diagnosis_requires_reason_to_close(self):
        d = self._diagnose().data['diagnoses'][0]
        self.assertEqual(self.request('post', 'diagnosis-status', {'status': 'ENTERED_IN_ERROR', 'reason': 'mal'}, ids=(d['id'],)).status_code, 400)
        self.assertEqual(Diagnosis.objects.get(pk=d['id']).status, 'ACTIVE')

    def test_diagnosis_links_only_valid_odontogram_finding(self):
        chart = DentalChart.objects.create(patient=self.patient)
        finding = DentalChartEvent.objects.create(chart=chart, branch=self.branch, author=self.dentist,
            action='ADD_FINDING', tooth_code='11', finding='CARIES', surface='I', note='De prueba')
        good = self._diagnose(odontogram_event_id=str(finding.pk))
        self.assertEqual(good.status_code, 201, good.data)
        self.assertEqual(good.data['diagnoses'][0]['odontogram_event_id'], str(finding.pk))
        bad = self._diagnose(odontogram_event_id=str(finding.pk), tooth_code='12')
        self.assertEqual(bad.status_code, 400)
        other_chart = DentalChart.objects.create(patient=self.other_patient)
        other_finding = DentalChartEvent.objects.create(chart=other_chart, branch=self.branch,
            author=self.dentist, action='ADD_FINDING', tooth_code='11', finding='CARIES', surface='I', note='Ajeno')
        self.assertEqual(self._diagnose(odontogram_event_id=str(other_finding.pk)).status_code, 400)

    def test_supernumerary_must_exist(self):
        self.assertEqual(self._diagnose(tooth_code='SN-0999').status_code, 400)
        chart = DentalChart.objects.create(patient=self.patient)
        DentalChartEvent.objects.create(chart=chart, branch=self.branch, author=self.dentist,
            action='ADD_SUPERNUMERARY', tooth_code='SN-0001', reference_tooth='11', note='Extra')
        self.assertEqual(self._diagnose(tooth_code='SN-0001').status_code, 201)

    def test_optional_code_system_requires_explicit_pair(self):
        self.assertEqual(self._diagnose(code_system='CIE-10').status_code, 400)
        self.assertEqual(self._diagnose(code_system='CIE-10', code='K02.9').status_code, 201)

    def test_plan_is_draft_cannot_activate_empty(self):
        p = self._plan()
        self.assertEqual(p.status_code, 201, p.data)
        plan = p.data['plans'][0]
        self.assertEqual(plan['status'], 'DRAFT')
        denied = self.request('post', 'plan-status', {'status': 'ACTIVE', 'expected_version': 0}, ids=(plan['id'],))
        self.assertEqual(denied.status_code, 400)
        self.assertEqual(TreatmentPlan.objects.get(pk=plan['id']).status, 'DRAFT')

    def test_item_invalid_priority_sessions_and_unknown_diagnosis(self):
        plan = self._plan().data['plans'][0]
        self.assertEqual(self._item(plan['id'], 0, priority='CRITICAL').status_code, 400)
        self.assertEqual(self._item(plan['id'], 0, estimated_sessions=0).status_code, 400)
        self.assertEqual(self._item(plan['id'], 0, diagnosis=str(self.other_patient.pk)).status_code, 400)
        self.assertEqual(TreatmentItem.objects.count(), 0)

    def test_plan_version_prevents_concurrent_changes(self):
        plan = self._plan().data['plans'][0]
        self.assertEqual(self._item(plan['id'], 0).status_code, 201)
        self.assertEqual(self._item(plan['id'], 0).status_code, 409)
        self.assertEqual(TreatmentItem.objects.count(), 1)

    def test_procedure_follows_valid_transitions_and_audits_completion(self):
        plan = self._plan().data['plans'][0]
        response = self._item(plan['id'], plan['version'])
        self.assertEqual(response.status_code, 201, response.data)
        plan = response.data['plans'][0]
        item = plan['items'][0]
        activated = self.request('post', 'plan-status', {'status': 'ACTIVE', 'expected_version': plan['version']}, ids=(plan['id'],))
        self.assertEqual(activated.status_code, 200, activated.data)
        plan = activated.data['plans'][0]
        cannot_skip = self.request('post', 'item-status', {
            'status': 'COMPLETED', 'appointment': str(self.appointment.pk),
            'reason': 'Procedimiento documentado.', 'expected_version': plan['version'],
        }, ids=(plan['id'], item['id']))
        self.assertEqual(cannot_skip.status_code, 400)
        started = self.request('post', 'item-status', {
            'status': 'IN_PROGRESS', 'expected_version': plan['version'],
        }, ids=(plan['id'], item['id']))
        self.assertEqual(started.status_code, 200, started.data)
        plan = started.data['plans'][0]
        missing = self.request('post', 'item-status', {
            'status': 'COMPLETED', 'reason': 'Se realizó según evolución.',
            'expected_version': plan['version'],
        }, ids=(plan['id'], item['id']))
        self.assertEqual(missing.status_code, 400)
        finished = self.request('post', 'item-status', {
            'status': 'COMPLETED', 'appointment': str(self.appointment.pk),
            'reason': 'Procedimiento realizado durante atención de prueba.', 'expected_version': plan['version'],
        }, ids=(plan['id'], item['id']))
        self.assertEqual(finished.status_code, 200, finished.data)
        self.assertEqual(finished.data['plans'][0]['items'][0]['status'], 'COMPLETED')
        self.assertEqual(TreatmentEvent.objects.filter(action='ITEM_COMPLETED', appointment=self.appointment).count(), 1)
        final_version = finished.data['plans'][0]['version']
        complete_plan = self.request('post', 'plan-status', {
            'status': 'COMPLETED', 'expected_version': final_version,
        }, ids=(plan['id'],))
        self.assertEqual(complete_plan.status_code, 200)
        self.assertEqual(complete_plan.data['plans'][0]['status'], 'COMPLETED')
        self.assertEqual(self._item(plan['id'], complete_plan.data['plans'][0]['version']).status_code, 400)

    def test_wrong_appointment_cannot_mark_performed(self):
        plan = self._plan().data['plans'][0]
        plan = self._item(plan['id'], 0).data['plans'][0]
        plan = self.request('post', 'plan-status', {'status': 'ACTIVE', 'expected_version': plan['version']}, ids=(plan['id'],)).data['plans'][0]
        item = plan['items'][0]
        plan = self.request('post', 'item-status', {'status': 'IN_PROGRESS', 'expected_version': plan['version']}, ids=(plan['id'], item['id'])).data['plans'][0]
        self.appointment.status = 'CONFIRMED'
        self.appointment.save(update_fields=['status'])
        invalid = self.request('post', 'item-status', {
            'status': 'COMPLETED', 'appointment': str(self.appointment.pk), 'reason': 'Procedimiento realizado en prueba.',
            'expected_version': plan['version'],
        }, ids=(plan['id'], item['id']))
        self.assertEqual(invalid.status_code, 400)
        self.assertEqual(TreatmentItem.objects.get(pk=item['id']).status, 'IN_PROGRESS')

    def test_completed_or_cancelled_are_immutable_and_no_delete(self):
        plan = self._plan().data['plans'][0]
        cancelled = self.request('post', 'plan-status', {
            'status': 'CANCELLED', 'reason': 'Plan creado erróneamente para ensayo.', 'expected_version': 0,
        }, ids=(plan['id'],))
        self.assertEqual(cancelled.status_code, 200)
        self.assertEqual(self.request('post', 'plan-status', {
            'status': 'ACTIVE', 'expected_version': 1,
        }, ids=(plan['id'],)).status_code, 400)
        self.client.force_authenticate(user=self.dentist)
        self.assertEqual(self.client.delete(self.url + f'?branch={self.branch.pk}').status_code, 405)

    def test_unauthorized_cannot_change_another_clinic_plan(self):
        plan = self._plan().data['plans'][0]
        self.assertEqual(self.request('post', 'plan-status', {
            'status': 'CANCELLED', 'reason': 'Un intento desde otra clínica.', 'expected_version': 0,
        }, user=self.outsider, ids=(plan['id'],), branch=self.other_branch.pk).status_code, 404)
        self.assertEqual(TreatmentPlan.objects.get(pk=plan['id']).status, 'DRAFT')

    def test_cannot_void_diagnosis_with_active_procedures(self):
        diagnosis = self._diagnose().data['diagnoses'][0]
        plan = self._plan().data['plans'][0]
        result = self._item(plan['id'], 0, diagnosis=diagnosis['id'])
        self.assertEqual(result.status_code, 201, result.data)
        denied = self.request('post', 'diagnosis-status', {
            'status': 'ENTERED_IN_ERROR', 'reason': 'Se registró por error, intentando invalidarlo.'
        }, ids=(diagnosis['id'],))
        self.assertEqual(denied.status_code, 400)

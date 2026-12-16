"""Validaciones automáticas: precios, alcance, trazabilidad y estados."""
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from django.contrib.auth import get_user_model
from django.urls import reverse
from django.utils import timezone
from rest_framework.test import APITestCase

from apps.accounts.models import Membership, MembershipBranch, MembershipRole, Role
from apps.organizations.models import Organization, Branch
from apps.patients.models import Patient, PatientBranch
from apps.professionals.models import Professional
from apps.bookings.models import Appointment
from apps.treatment.models import TreatmentPlan, TreatmentItem
from .models import Estimate, EstimateLine, EstimateEvent


class EstimateTests(APITestCase):
    def setUp(self):
        User = get_user_model()
        self.dentist = User.objects.create_user(username='q_dentist', email='qd@test.local', password='Test123!')
        self.reception = User.objects.create_user(username='q_reception', email='qr@test.local', password='Test123!')
        self.other = User.objects.create_user(username='q_other', email='qo@test.local', password='Test123!')
        self.org = Organization.objects.create(name='Clínica cotizaciones A', tax_id='88111000-1')
        self.other_org = Organization.objects.create(name='Clínica cotizaciones B', tax_id='88111000-2')
        self.branch = Branch.objects.create(organization=self.org, name='Central', code='Q01')
        self.foreign_branch = Branch.objects.create(organization=self.other_org, name='Externa', code='Q02')
        dent_role = Role.objects.create(code='DENTIST', name='Odontólogo')
        recep_role = Role.objects.create(code='RECEPTION', name='Recepción')
        self._membership(self.dentist, self.org, self.branch, dent_role)
        self._membership(self.reception, self.org, self.branch, recep_role)
        self._membership(self.other, self.other_org, self.foreign_branch, dent_role)
        prof = Professional.objects.create(user=self.dentist, rut='12.345.678-5')
        self.patient = Patient.objects.create(organization=self.org, document_type='NONE',
                                             document_number='', first_name='Prueba',
                                             paternal_last_name='Presupuesto')
        self.foreign_patient = Patient.objects.create(organization=self.other_org,
                    document_type='NONE', document_number='', first_name='Externo', paternal_last_name='Prueba')
        PatientBranch.objects.create(patient=self.patient, branch=self.branch)
        PatientBranch.objects.create(patient=self.foreign_patient, branch=self.foreign_branch)
        start = datetime(2027, 1, 11, 9, tzinfo=ZoneInfo('America/Santiago'))
        Appointment.objects.create(branch=self.branch, patient=self.patient, professional=prof,
                                   created_by=self.reception, start_at=start,
                                   end_at=start + timedelta(minutes=30), status='CONFIRMED')
        self.plan = TreatmentPlan.objects.create(patient=self.patient, branch=self.branch,
                       author=self.dentist, title='Plan de prueba', objective='Tratamiento integral de prueba.')
        self.a = TreatmentItem.objects.create(plan=self.plan, description='Restauración directa en 11', tooth_code='11')
        self.b = TreatmentItem.objects.create(plan=self.plan, description='Profilaxis y evaluación')

    def _membership(self, user, org, branch, role):
        m = Membership.objects.create(user=user, organization=org, all_branches_access=False)
        MembershipRole.objects.create(membership=m, role=role)
        MembershipBranch.objects.create(membership=m, branch=branch)

    def call(self, method, endpoint, data=None, *, user=None, patient=None, estimate=None, branch=None):
        self.client.force_authenticate(user=user or self.dentist)
        args = [patient or self.patient.pk]
        if estimate is not None:
            args.append(estimate)
        url = reverse('estimates:' + endpoint, args=args)
        url += f'?branch={branch or self.branch.pk}'
        if method == 'GET':
            return self.client.get(url)
        return self.client.post(url, data or {}, format='json')

    def create(self):
        response = self.call('POST', 'collection', {'plan_id': str(self.plan.pk)})
        self.assertEqual(response.status_code, 201, response.data)
        return response.data

    def edit(self, quote, prices=(45000, 30000), discount=5000, **kw):
        data = {
            'expected_version': quote['version'],
            'notes': 'Precios orientativos de prueba.',
            'valid_until': (timezone.localdate() + timedelta(days=20)).isoformat(),
            'discount_amount': discount,
            'lines': [{ 'id': line['id'], 'quantity': 1, 'unit_price': price }
                      for line, price in zip(quote['lines'], prices)],
        }
        data.update(kw)
        return self.call('POST', 'update', data, estimate=quote['id'])

    def issue(self, quote):
        return self.call('POST', 'status', {'expected_version': quote['version'],
             'status': 'ISSUED'}, estimate=quote['id'])

    def test_empty_collection(self):
        r = self.call('GET', 'collection')
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.data['estimates'], [])
        self.assertIn('no-store', r['Cache-Control'])

    def test_creates_draft_with_snapshot_of_plan(self):
        quote = self.create()
        self.assertEqual(quote['number'], 'COT-000001')
        self.assertEqual(quote['status'], 'DRAFT')
        self.assertEqual(quote['total'], 0)
        self.assertEqual(len(quote['lines']), 2)
        self.a.description = 'Nuevo título fuera del presupuesto'
        self.a.save(update_fields=['description'])
        self.assertEqual(self.call('GET', 'detail', estimate=quote['id']).data['lines'][0]['description'],
                         'Restauración directa en 11')
        self.assertEqual(EstimateEvent.objects.count(), 1)

    def test_branch_sequence_not_reused(self):
        first, second = self.create(), self.create()
        self.assertEqual(first['number'], 'COT-000001')
        self.assertEqual(second['number'], 'COT-000002')
        self.assertEqual(Estimate.objects.count(), 2)

    def test_prices_discount_and_total_clp(self):
        quote = self.create()
        r = self.edit(quote)
        self.assertEqual(r.status_code, 200, r.data)
        self.assertEqual(r.data['subtotal'], 75000)
        self.assertEqual(r.data['discount_amount'], 5000)
        self.assertEqual(r.data['total'], 70000)
        self.assertEqual(r.data['currency'], 'CLP')
        self.assertEqual(r.data['version'], 1)
        self.assertEqual(EstimateEvent.objects.count(), 2)

    def test_money_must_be_integer_and_no_excessive_discount(self):
        quote = self.create()
        for invalid in (-1, 22.5, True, '20000', 1000000001):
            lines = [{'id': x['id'], 'quantity': 1, 'unit_price': invalid} for x in quote['lines']]
            self.assertEqual(self.edit(quote, lines=lines).status_code, 400)
        self.assertEqual(self.edit(quote, discount=100000).status_code, 400)
        self.assertEqual(Estimate.objects.get(pk=quote['id']).total, 0)

    def test_reject_missing_duplicate_or_foreign_lines(self):
        quote = self.create()
        self.assertEqual(self.edit(quote, lines=[]).status_code, 400)
        line = quote['lines'][0]
        self.assertEqual(self.edit(quote, lines=[{'id': line['id'], 'quantity': 1, 'unit_price': 10000}]).status_code, 400)
        self.assertEqual(self.edit(quote, lines=[{'id': line['id'], 'quantity': 1, 'unit_price': 10000}] * 2).status_code, 400)
        self.assertEqual(self.edit(quote, lines=[{'id': str(self.plan.pk), 'quantity': 1, 'unit_price': 10000}]).status_code, 400)

    def test_requires_complete_prices_before_issuing(self):
        quote = self.create()
        self.assertEqual(self.issue(quote).status_code, 400)
        self.assertEqual(Estimate.objects.get(pk=quote['id']).status, 'DRAFT')

    def test_issue_locks_amounts_and_preserves_history(self):
        quote = self.edit(self.create()).data
        r = self.issue(quote)
        self.assertEqual(r.status_code, 200, r.data)
        self.assertEqual(r.data['status'], 'ISSUED')
        self.assertEqual(r.data['total'], 70000)
        self.assertEqual(len(r.data['events']), 3)
        self.assertEqual(self.edit(r.data).status_code, 400)
        self.assertEqual(self.issue(r.data).status_code, 400)
        self.assertEqual(EstimateLine.objects.count(), 2)

    def test_reject_stale_version_without_overwriting(self):
        quote = self.create()
        self.assertEqual(self.edit(quote).status_code, 200)
        stale = self.edit(quote)
        self.assertEqual(stale.status_code, 409)
        self.assertEqual(Estimate.objects.get(pk=quote['id']).total, 70000)

    def test_changed_plan_cannot_be_issued(self):
        quote = self.edit(self.create()).data
        self.plan.version += 1
        self.plan.save(update_fields=['version'])
        self.assertEqual(self.issue(quote).status_code, 409)
        self.assertEqual(Estimate.objects.get(pk=quote['id']).status, 'DRAFT')

    def test_accept_requires_evidence_and_never_implies_signature(self):
        issued = self.issue(self.edit(self.create()).data).data
        invalid = self.call('POST', 'status', {'status': 'ACCEPTED', 'expected_version': issued['version'],
                                              'reason': 'Conforme con el valor.'}, estimate=issued['id'])
        self.assertEqual(invalid.status_code, 400)
        r = self.call('POST', 'status', {'status': 'ACCEPTED', 'expected_version': issued['version'],
                    'reason': 'Conformidad comunicada para prueba.', 'decision_method': 'IN_PERSON',
                    'decision_reference': 'Registro de prueba 001'}, estimate=issued['id'])
        self.assertEqual(r.status_code, 200, r.data)
        self.assertEqual(r.data['status'], 'ACCEPTED')
        self.assertIn('no constituye firma digital', str(r.data['events'][-1]['snapshot']['notice']))
        self.assertEqual(self.call('POST', 'status', {'status': 'VOIDED',
            'expected_version': r.data['version'], 'reason': 'Rectificacion posterior'}, estimate=issued['id']).status_code, 400)

    def test_reject_and_void_with_reasons(self):
        issued = self.issue(self.edit(self.create()).data).data
        rejected = self.call('POST', 'status', {'status': 'REJECTED',
                 'expected_version': issued['version'], 'reason': 'Paciente no acepta presupuesto.'}, estimate=issued['id'])
        self.assertEqual(rejected.status_code, 200)
        self.assertEqual(rejected.data['status'], 'REJECTED')
        draft = self.create()
        voided = self.call('POST', 'status', {'status': 'VOIDED', 'expected_version': draft['version'],
                  'reason': 'Presupuesto duplicado en prueba.'}, estimate=draft['id'])
        self.assertEqual(voided.status_code, 200)
        self.assertEqual(voided.data['status'], 'VOIDED')

    def test_reception_cannot_read_clinical_budget(self):
        quote = self.create()
        self.assertEqual(self.call('GET', 'collection', user=self.reception).status_code, 404)
        self.assertEqual(self.call('GET', 'detail', estimate=quote['id'], user=self.reception).status_code, 404)
        self.assertEqual(self.call('POST', 'status', {'status': 'ISSUED', 'expected_version': 0},
                                   estimate=quote['id'], user=self.reception).status_code, 404)

    def test_foreign_clinic_and_patient_cannot_access(self):
        quote = self.create()
        self.assertEqual(self.call('GET', 'detail', estimate=quote['id'], user=self.other).status_code, 404)
        self.assertEqual(self.call('GET', 'detail', estimate=quote['id'], branch=self.foreign_branch.pk).status_code, 404)
        self.assertEqual(self.call('GET', 'collection', patient=self.foreign_patient.pk).status_code, 404)

    def test_empty_plan_and_closed_plan_refused(self):
        TreatmentItem.objects.all().update(status='CANCELLED')
        self.assertEqual(self.call('POST', 'collection', {'plan_id': str(self.plan.pk)}).status_code, 400)
        self.plan.status = 'CANCELLED'
        self.plan.save(update_fields=['status'])
        self.assertEqual(self.call('POST', 'collection', {'plan_id': str(self.plan.pk)}).status_code, 400)

    def test_bad_date_and_unknown_fields_refused(self):
        quote = self.create()
        self.assertEqual(self.edit(quote, valid_until='2022-01-01').status_code, 400)
        self.assertEqual(self.edit(quote, valid_until='2027-22-02').status_code, 400)
        self.assertEqual(self.edit(quote, unauthorized=3).status_code, 400)

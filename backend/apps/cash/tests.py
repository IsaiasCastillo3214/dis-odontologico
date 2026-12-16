"""Pruebas funcionales de caja: no ejecutar con datos reales."""
from django.contrib.auth import get_user_model
from django.urls import reverse
from rest_framework.test import APITestCase

from apps.accounts.models import Membership, MembershipBranch, MembershipRole, Role
from apps.organizations.models import Organization, Branch
from apps.patients.models import Patient
from apps.treatment.models import TreatmentPlan
from apps.estimates.models import Estimate
from .models import CashSession, CashPayment
from uuid import uuid4


class CashTests(APITestCase):
    def setUp(self):
        User = get_user_model()
        self.admin = User.objects.create_user(username='cash_admin', email='ca@dis.test', password='Test123!')
        self.reception = User.objects.create_user(username='cash_recep', email='cr@dis.test', password='Test123!')
        self.other = User.objects.create_user(username='cash_other', email='co@dis.test', password='Test123!')
        self.org = Organization.objects.create(name='Caja Clínica A', tax_id='91000000-1')
        self.branch = Branch.objects.create(organization=self.org, name='Central', code='CASH1')
        org_b = Organization.objects.create(name='Caja Clínica B', tax_id='91000000-2')
        self.other_branch = Branch.objects.create(organization=org_b, name='Otra', code='CASH2')
        admin_role, _ = Role.objects.get_or_create(code='ADMIN', defaults={'name':'Administrador'})
        rec_role, _ = Role.objects.get_or_create(code='RECEPTION', defaults={'name':'Recepción'})
        for user, org, branch, role in ((self.admin,self.org,self.branch,admin_role),
                                        (self.reception,self.org,self.branch,rec_role),
                                        (self.other,org_b,self.other_branch,admin_role)):
            m = Membership.objects.create(user=user, organization=org, all_branches_access=False)
            MembershipRole.objects.create(membership=m, role=role)
            MembershipBranch.objects.create(membership=m, branch=branch)
        self.patient = Patient.objects.create(organization=self.org, document_type='NONE', document_number='',
                                              first_name='Paciente', paternal_last_name='Caja')
        self.plan = TreatmentPlan.objects.create(patient=self.patient, branch=self.branch, author=self.admin,
                                                  title='Plan prueba', objective='Objetivo ficticio')
        self.quote = Estimate.objects.create(branch=self.branch, patient=self.patient, plan=self.plan,
                                             plan_version=self.plan.version, sequence=1, number='COT-CASH-001',
                                             created_by=self.admin, valid_until='2027-12-30', status='ACCEPTED',
                                             subtotal=70000, total=70000)

    def endpoint(self, name, *, user=None, suffix=None):
        self.client.force_authenticate(user=user or self.admin)
        url = reverse('cash:' + name, args=[suffix] if suffix else [])
        return url + f'?branch={self.branch.pk}'

    def open(self):
        r = self.client.post(self.endpoint('sessions'), {'branch': str(self.branch.pk), 'opening_cash_clp': 10000}, format='json')
        self.assertEqual(r.status_code, 201, r.data)
        return r.data

    def pay(self, amount=30000, method='CASH', token=None):
        return self.client.post(self.endpoint('payments',user=self.reception), {
            'branch': str(self.branch.pk), 'estimate_id':str(self.quote.pk),
            'amount_clp':amount, 'method':method, 'reference':'REF-123' if method != 'CASH' else '',
            'client_token':str(token or uuid4()),
        },format='json')

    def test_requires_session_and_acceptance(self):
        self.assertEqual(self.pay().status_code, 400)
        self.open()
        self.quote.status='ISSUED'; self.quote.save(update_fields=['status'])
        self.assertEqual(self.pay().status_code, 400)
        self.assertEqual(CashPayment.objects.count(), 0)

    def test_open_unique_and_reception_cannot_open(self):
        self.client.force_authenticate(user=self.reception)
        r=self.client.post(self.endpoint('sessions',user=self.reception),
                           {'branch':str(self.branch.pk),'opening_cash_clp':0},format='json')
        self.assertEqual(r.status_code,404)
        self.open()
        self.assertEqual(self.client.post(self.endpoint('sessions'),
            {'branch':str(self.branch.pk),'opening_cash_clp':0},format='json').status_code,400)

    def test_partial_payment_balance_and_overpayment(self):
        self.open()
        self.assertEqual(self.pay().status_code,201)
        self.assertEqual(self.pay(40000,'TRANSFER').status_code,201)
        self.assertEqual(self.pay(1).status_code,400)
        data=self.client.get(self.endpoint('overview',user=self.reception)).data
        self.assertEqual(data['receivables'][0]['balance_clp'],0)
        self.assertEqual(data['summary']['expected_cash_clp'],40000)

    def test_duplicate_request_is_idempotent(self):
        self.open()
        token=uuid4()
        first=self.pay(token=token)
        again=self.pay(token=token)
        self.assertEqual(first.status_code,201)
        self.assertEqual(again.status_code,200)
        self.assertEqual(CashPayment.objects.count(),1)
        self.assertEqual(self.pay(40000,token=token).status_code,400)

    def test_void_requires_admin_and_restores_balance(self):
        self.open()
        p=self.pay()
        self.client.force_authenticate(user=self.reception)
        payload={'branch':str(self.branch.pk),'reason':'Pago de prueba duplicado.'}
        self.assertEqual(self.client.post(self.endpoint('void',user=self.reception,suffix=p.data['id']),payload,format='json').status_code,404)
        self.client.force_authenticate(user=self.admin)
        self.assertEqual(self.client.post(self.endpoint('void',suffix=p.data['id']),payload,format='json').status_code,200)
        self.assertEqual(self.client.post(self.endpoint('void',suffix=p.data['id']),payload,format='json').status_code,400)
        self.assertEqual(self.client.get(self.endpoint('overview')).data['receivables'][0]['balance_clp'],70000)

    def test_closing_cash_difference_and_locked(self):
        session=self.open()
        self.pay(30000)
        close=self.client.post(self.endpoint('close',suffix=session['id']),{
            'branch':str(self.branch.pk),'declared_cash_clp':39000,'closing_note':'Arqueo ficticio.'},format='json')
        self.assertEqual(close.status_code,200,close.data)
        self.assertEqual(close.data['difference_cash_clp'],-1000)
        self.assertEqual(self.pay(1000).status_code,400)
        self.assertEqual(self.client.post(self.endpoint('close',suffix=session['id']),{
            'branch':str(self.branch.pk),'declared_cash_clp':0},format='json').status_code,400)

    def test_outsider_cannot_view_or_pay(self):
        self.open()
        self.client.force_authenticate(user=self.other)
        self.assertEqual(self.client.get(self.endpoint('overview',user=self.other)).status_code,404)
        self.assertEqual(self.client.post(self.endpoint('payments',user=self.other),{
            'branch':str(self.branch.pk),'estimate_id':str(self.quote.pk),'amount_clp':1000,
            'method':'CASH','client_token':str(uuid4())},format='json').status_code,404)

    def test_reject_malformed_money_and_reference(self):
        self.open()
        for bad in [-1,0,1.5,'2000',True,2000000001]:
            self.assertEqual(self.pay(bad).status_code,400)
        self.assertEqual(self.pay(1000,'CARD').status_code,201)
        self.assertEqual(CashPayment.objects.count(),1)

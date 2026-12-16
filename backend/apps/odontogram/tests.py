"""Pruebas del odontograma: roles, aislamiento, FDI, historial y conflictos."""
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo

from django.contrib.auth import get_user_model
from django.test import SimpleTestCase
from django.urls import reverse
from rest_framework.test import APITestCase

from apps.accounts.models import Membership, MembershipBranch, MembershipRole, Role
from apps.bookings.models import Appointment
from apps.organizations.models import Branch, Organization
from apps.patients.models import Patient, PatientBranch
from apps.professionals.models import Professional
from .domain import ALL_FDI, PRIMARY, PERMANENT, build_snapshot, valid_surface
from .models import DentalChart, DentalChartEvent


class DentitionRulesTests(SimpleTestCase):
    def test_fdi_codes_and_segments(self):
        self.assertEqual(len(PERMANENT), 32)
        self.assertEqual(len(PRIMARY), 20)
        self.assertEqual(len(set(ALL_FDI)), 52)
        for code in ('18', '11', '21', '28', '48', '41', '31', '38', '55', '51', '61', '65', '85', '81', '71', '75'):
            self.assertIn(code, ALL_FDI)

    def test_incisal_and_occlusal_surfaces_are_exclusive(self):
        self.assertTrue(valid_surface('11', 'I'))
        self.assertFalse(valid_surface('11', 'O'))
        self.assertTrue(valid_surface('16', 'O'))
        self.assertFalse(valid_surface('16', 'I'))
        self.assertTrue(valid_surface('SN-0001', 'I', '11'))
        self.assertFalse(valid_surface('SN-0001', 'O', '11'))


class OdontogramAPITests(APITestCase):
    def setUp(self):
        User = get_user_model()
        self.dentist = User.objects.create_user(username='odontogram_dentist', email='odontogram_d@test.local', password='Test123!')
        self.reception = User.objects.create_user(username='odontogram_reception', email='odontogram_r@test.local', password='Test123!')
        self.admin = User.objects.create_user(username='odontogram_admin', email='odontogram_a@test.local', password='Test123!')
        self.outsider = User.objects.create_user(username='odontogram_outsider', email='odontogram_o@test.local', password='Test123!')
        self.other_dentist = User.objects.create_user(username='odontogram_other_dentist', email='odontogram_d2@test.local', password='Test123!')
        self.org = Organization.objects.create(name='Odontograma Prueba A', tax_id='99770111-1')
        self.other_org = Organization.objects.create(name='Odontograma Prueba B', tax_id='99770111-2')
        self.branch = Branch.objects.create(organization=self.org, name='Sucursal Test A', code='O1')
        self.branch_b = Branch.objects.create(organization=self.other_org, name='Sucursal Test B', code='O2')
        r_dentist = Role.objects.create(code='DENTIST', name='Odontólogo')
        r_reception = Role.objects.create(code='RECEPTION', name='Recepción')
        r_admin = Role.objects.create(code='ADMIN', name='Administración')
        for user,org,branch,role in [
            (self.dentist,self.org,self.branch,r_dentist),
            (self.other_dentist,self.org,self.branch,r_dentist),
            (self.reception,self.org,self.branch,r_reception),
            (self.admin,self.org,self.branch,r_admin),
            (self.outsider,self.other_org,self.branch_b,r_dentist),
        ]:
            m = Membership.objects.create(user=user, organization=org, all_branches_access=False)
            MembershipRole.objects.create(membership=m, role=role)
            MembershipBranch.objects.create(membership=m, branch=branch)
        self.professional = Professional.objects.create(user=self.dentist, rut='12.345.678-5')
        self.patient = Patient.objects.create(organization=self.org, document_type='NONE', document_number='', first_name='Paciente', paternal_last_name='Odontograma')
        self.other_patient = Patient.objects.create(organization=self.org, document_type='NONE', document_number='', first_name='Paciente', paternal_last_name='Sin cita')
        PatientBranch.objects.create(patient=self.patient, branch=self.branch)
        PatientBranch.objects.create(patient=self.other_patient, branch=self.branch)
        start = datetime(2027, 1, 11, 10, tzinfo=ZoneInfo('America/Santiago'))
        Appointment.objects.create(branch=self.branch, professional=self.professional, patient=self.patient, created_by=self.reception,
                                   start_at=start, end_at=start+timedelta(minutes=30), status='IN_PROGRESS')
        self.url = reverse('odontogram:patient-odontogram', args=[self.patient.pk])

    def get_chart(self, user=None, *, branch=None, url=None):
        self.client.force_authenticate(user=user or self.dentist)
        return self.client.get(url or self.url, {'branch': str((branch or self.branch).pk)})

    def post_chart(self, payload, user=None, *, branch=None):
        self.client.force_authenticate(user=user or self.dentist)
        return self.client.post(self.url+f'?branch={(branch or self.branch).pk}', payload, format='json')

    def state(self, code='11', state='PRESENT', version=0):
        return self.post_chart({'action':'SET_STATE','tooth_code':code,'state':state,'note':'Registro de prueba estructurado.', 'expected_version':version})

    def test_blank_chart_has_52_unassessed_positions_and_no_write(self):
        r = self.get_chart()
        self.assertEqual(r.status_code, 200, r.data)
        self.assertEqual(len(r.data['teeth']), 52)
        self.assertTrue(all(t['state']=='UNASSESSED' for t in r.data['teeth']))
        self.assertEqual(r.data['version'], 0)
        self.assertEqual(r.data['events_total'], 0)
        self.assertFalse(DentalChart.objects.exists())
        self.assertEqual(r['Cache-Control'],'private, no-store')

    def test_roles_and_other_orgs_cannot_read_or_modify(self):
        for user,branch in [(self.reception,self.branch),(self.admin,self.branch),(self.outsider,self.branch_b),
                            (self.other_dentist,self.branch)]:
            r = self.get_chart(user,branch=branch)
            self.assertEqual(r.status_code,404,r.data)
            r = self.post_chart({'action':'SET_STATE','tooth_code':'11','state':'PRESENT','note':'No autorizado', 'expected_version':0},user,branch=branch)
            self.assertEqual(r.status_code,404,r.data)
        self.assertEqual(DentalChartEvent.objects.count(),0)

    def test_unassigned_patient_is_not_visible(self):
        url=reverse('odontogram:patient-odontogram',args=[self.other_patient.pk])
        self.assertEqual(self.get_chart(url=url).status_code,404)

    def test_create_state_and_history_append_only(self):
        r=self.state()
        self.assertEqual(r.status_code,201,r.data)
        self.assertEqual(r.data['version'],1)
        tooth=next(t for t in r.data['teeth'] if t['code']=='11')
        self.assertEqual(tooth['state'],'PRESENT')
        self.assertEqual(r.data['events_total'],1)
        r=self.state('11','EXTRACTED',1)
        self.assertEqual(r.status_code,201,r.data)
        self.assertEqual(next(t for t in r.data['teeth'] if t['code']=='11')['state'],'EXTRACTED')
        self.assertEqual(DentalChartEvent.objects.count(),2)

    def test_stale_version_is_rejected_without_new_event(self):
        self.assertEqual(self.state().status_code,201)
        r=self.state('12','PRESENT',0)
        self.assertEqual(r.status_code,409,r.data)
        self.assertEqual(DentalChartEvent.objects.count(),1)

    def test_invalid_code_surface_and_note_are_rejected(self):
        self.assertEqual(self.state('19').status_code,400)
        self.assertEqual(self.post_chart({'action':'SET_STATE','tooth_code':'11','state':'PRESENT','note':'x','expected_version':0}).status_code,400)
        self.assertEqual(self.state().status_code,201)
        bad=self.post_chart({'action':'ADD_FINDING','tooth_code':'11','finding':'CARIES','surface':'O',
                            'note':'Caries en cara inadecuada.', 'expected_version':1})
        self.assertEqual(bad.status_code,400,bad.data)
        self.assertEqual(DentalChartEvent.objects.count(),1)

    def test_finding_requires_recorded_tooth_and_can_be_resolved(self):
        r=self.post_chart({'action':'ADD_FINDING','tooth_code':'11','finding':'CARIES','surface':'I',
                           'note':'Hallazgo de prueba','expected_version':0})
        self.assertEqual(r.status_code,400)
        self.assertEqual(self.state().status_code,201)
        r=self.post_chart({'action':'ADD_FINDING','tooth_code':'11','finding':'CARIES','surface':'I',
                           'note':'Lesión clínica de prueba', 'expected_version':1})
        self.assertEqual(r.status_code,201,r.data)
        tooth=next(t for t in r.data['teeth'] if t['code']=='11')
        self.assertEqual(len(tooth['findings']),1)
        finding_id=tooth['findings'][0]['id']
        r=self.post_chart({'action':'RESOLVE_FINDING','tooth_code':'11','target_event':finding_id,
                           'note':'Tratamiento registrado', 'expected_version':2})
        self.assertEqual(r.status_code,201,r.data)
        self.assertEqual(len(next(t for t in r.data['teeth'] if t['code']=='11')['findings']),0)
        self.assertEqual(r.data['events_total'],3)
        r=self.post_chart({'action':'RESOLVE_FINDING','tooth_code':'11','target_event':finding_id,
                           'note':'Resolver dos veces', 'expected_version':3})
        self.assertEqual(r.status_code,400)

    def test_supernumerary_has_internal_not_fdi_code_and_persists(self):
        r=self.post_chart({'action':'ADD_SUPERNUMERARY','reference_tooth':'11',
                           'note':'Pieza adicional observada junto a 11', 'expected_version':0})
        self.assertEqual(r.status_code,201,r.data)
        extra=[t for t in r.data['teeth'] if t['code'].startswith('SN-')]
        self.assertEqual(len(extra),1)
        self.assertEqual(extra[0]['reference_tooth'],'11')
        self.assertEqual(extra[0]['dentition'],'PERMANENT')
        self.assertEqual(len(r.data['teeth']),53)
        r=self.state(extra[0]['code'],'IMPACTED',1)
        self.assertEqual(r.status_code,201,r.data)
        self.assertEqual(next(t for t in r.data['teeth'] if t['code']==extra[0]['code'])['state'],'IMPACTED')
        self.assertEqual(self.post_chart({'action':'ADD_SUPERNUMERARY','reference_tooth':'99',
                                          'note':'Posición no válida', 'expected_version':2}).status_code,400)

    def test_void_state_restores_previous_derived_state_and_keeps_events(self):
        a=self.state('11','PRESENT',0)
        b=self.state('11','MISSING',1)
        target=b.data['events'][0]['id']
        r=self.post_chart({'action':'VOID_EVENT','target_event':target,'note':'Error de transcripción detectado',
                           'expected_version':2})
        self.assertEqual(r.status_code,201,r.data)
        self.assertEqual(next(t for t in r.data['teeth'] if t['code']=='11')['state'],'PRESENT')
        self.assertEqual(DentalChartEvent.objects.count(),3)
        previous=next(e for e in r.data['events'] if e['id']==target)
        self.assertTrue(previous['voided'])
        self.assertEqual(self.post_chart({'action':'VOID_EVENT','target_event':target,'note':'Intento duplicado',
                                          'expected_version':3}).status_code,400)

    def test_critical_state_requires_resolving_active_findings(self):
        self.state()
        self.post_chart({'action':'ADD_FINDING','tooth_code':'11','finding':'CARIES','surface':'I',
                         'note':'Hallazgo clínico existente', 'expected_version':1})
        response=self.state('11','EXTRACTED',2)
        self.assertEqual(response.status_code,400,response.data)
        self.assertEqual(DentalChartEvent.objects.count(),2)

    def test_void_finding_with_active_resolution_is_rejected(self):
        self.state()
        f=self.post_chart({'action':'ADD_FINDING','tooth_code':'11','finding':'FRACTURE','surface':'WHOLE',
                           'note':'Fractura de prueba','expected_version':1})
        finding_id=f.data['events'][0]['id']
        self.post_chart({'action':'RESOLVE_FINDING','tooth_code':'11','target_event':finding_id,
                         'note':'Resuelto en atención', 'expected_version':2})
        denied=self.post_chart({'action':'VOID_EVENT','target_event':finding_id,
                                'note':'Corrección de registro','expected_version':3})
        self.assertEqual(denied.status_code,400)

    def test_unknown_fields_rejected_and_no_delete_endpoint(self):
        r=self.post_chart({'action':'SET_STATE','tooth_code':'11','state':'PRESENT','note':'Registro de prueba',
                           'expected_version':0,'clinical_note':'dato adicional'})
        self.assertEqual(r.status_code,400,r.data)
        self.client.force_authenticate(user=self.dentist)
        self.assertEqual(self.client.delete(self.url+f'?branch={self.branch.pk}').status_code,405)

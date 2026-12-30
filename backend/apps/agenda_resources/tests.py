"""Pruebas de permisos, turnos, retenciones, vencimiento y exclusión de recursos.

Deben ejecutarse con PostgreSQL; SQLite no implementa ExclusionConstraint.
"""
from datetime import date, datetime, time, timedelta
from zoneinfo import ZoneInfo

from django.contrib.auth import get_user_model
from django.utils import timezone
from rest_framework.test import APITestCase

from apps.accounts.models import Membership, MembershipBranch, MembershipRole, Role
from apps.organizations.models import Organization, Branch
from apps.professionals.models import Professional
from apps.appointments.models import ProfessionalSchedule
from apps.patients.models import Patient, PatientBranch
from apps.bookings.models import Appointment
from .models import BranchAgendaSettings, DentalChair, SlotHold, AppointmentChair


DT = ZoneInfo('America/Santiago')
DAY = date(2030,1,7)  # lunes


def at(hour, minute=0):
    return datetime(2030,1,7,hour,minute,tzinfo=DT)


class AgendaResourcesTests(APITestCase):
    def setUp(self):
        User = get_user_model()
        self.admin=User.objects.create_user(username='chair_admin',email='chair_admin@example.test',password='Test123!')
        self.recep=User.objects.create_user(username='chair_recep',email='chair_recep@example.test',password='Test123!')
        self.other=User.objects.create_user(username='chair_other',email='chair_other@example.test',password='Test123!')
        self.dentist=User.objects.create_user(username='chair_dentist',email='chair_dentist@example.test',password='Test123!')
        self.org=Organization.objects.create(name='Organización recursos',tax_id='76543111-1')
        self.org2=Organization.objects.create(name='Organización ajena',tax_id='76543111-2')
        self.branch=Branch.objects.create(organization=self.org,name='Central',code='CT-1')
        self.branch2=Branch.objects.create(organization=self.org2,name='Ajena',code='CT-2')
        self.radmin=Role.objects.create(code='ADMIN',name='Administración')
        self.rrecep=Role.objects.create(code='RECEPTION',name='Recepción')
        self.rdent=Role.objects.create(code='DENTIST',name='Odontólogo')
        for user,org,branch,role in [
            (self.admin,self.org,self.branch,self.radmin),
            (self.recep,self.org,self.branch,self.rrecep),
            (self.other,self.org2,self.branch2,self.rrecep),
            (self.dentist,self.org,self.branch,self.rdent),
        ]:
            m=Membership.objects.create(user=user,organization=org,all_branches_access=False)
            MembershipRole.objects.create(membership=m,role=role)
            MembershipBranch.objects.create(membership=m,branch=branch)
        self.prof=Professional.objects.create(user=self.dentist,rut='15.123.456-7')
        ProfessionalSchedule.objects.create(professional=self.prof,branch=self.branch,weekday=0,
            start_time=time(9),end_time=time(13),valid_from=date(2030,1,1))
        self.patient=Patient.objects.create(organization=self.org,document_type='NONE',document_number='',
            first_name='Paciente',paternal_last_name='Prueba')
        PatientBranch.objects.create(patient=self.patient,branch=self.branch)
        self.chair=DentalChair.objects.create(branch=self.branch,name='Silla 1')

    def auth(self,user):self.client.force_authenticate(user=user)
    def assignment(self,**extra):
        return dict(branch=str(self.branch.pk),chair=str(self.chair.pk),professional=str(self.prof.pk),
                    weekday=0,start_time='09:00',end_time='13:00',valid_from='2030-01-01',**extra)
    def hold_data(self,**extra):
        return dict(branch=str(self.branch.pk),professional=str(self.prof.pk),
                    start_at=at(9).isoformat(),end_at=at(9,30).isoformat(),**extra)
    def booking_data(self,**extra):
        return dict(branch=str(self.branch.pk),professional=str(self.prof.pk),patient=str(self.patient.pk),
                    start_at=at(9).isoformat(),end_at=at(9,30).isoformat(),administrative_note='',**extra)

    def test_default_mode_without_chairs(self):
        self.auth(self.recep)
        response=self.client.get('/api/v1/agenda-resources/settings/',{'branch':str(self.branch.pk)})
        self.assertEqual(response.status_code,200,response.data)
        self.assertFalse(response.data['use_chairs'])

    def test_reception_cannot_enable_chairs(self):
        self.auth(self.recep)
        r=self.client.patch('/api/v1/agenda-resources/settings/',{'branch':str(self.branch.pk),'use_chairs':True},format='json')
        self.assertEqual(r.status_code,403)

    def test_admin_enables_chairs_and_requires_assignment(self):
        self.auth(self.admin)
        r=self.client.patch('/api/v1/agenda-resources/settings/',{'branch':str(self.branch.pk),'use_chairs':True},format='json')
        self.assertEqual(r.status_code,200,r.data)
        self.auth(self.recep)
        response=self.client.post('/api/v1/bookings/',self.booking_data(),format='json')
        self.assertEqual(response.status_code,400,response.data)

    def test_chair_cannot_be_created_by_reception(self):
        self.auth(self.recep)
        r=self.client.post('/api/v1/agenda-resources/chairs/',{'branch':str(self.branch.pk),'name':'Silla 2'},format='json')
        self.assertEqual(r.status_code,403)

    def test_assignments_reject_overlap(self):
        self.auth(self.admin)
        r=self.client.post('/api/v1/agenda-resources/assignments/',self.assignment(),format='json')
        self.assertEqual(r.status_code,201,r.data)
        r=self.client.post('/api/v1/agenda-resources/assignments/',self.assignment(),format='json')
        self.assertEqual(r.status_code,400,r.data)

    def test_foreign_clinic_cannot_see_chairs(self):
        self.auth(self.other)
        r=self.client.get('/api/v1/agenda-resources/chairs/',{'branch':str(self.branch.pk)})
        self.assertIn(r.status_code,(403,404))

    def test_reception_hold_blocks_other_attempt(self):
        self.auth(self.recep)
        one=self.client.post('/api/v1/agenda-resources/holds/',self.hold_data(),format='json')
        self.assertEqual(one.status_code,201,one.data)
        two=self.client.post('/api/v1/agenda-resources/holds/',self.hold_data(),format='json')
        self.assertEqual(two.status_code,400,two.data)
        self.assertEqual(SlotHold.objects.count(),1)

    def test_expired_hold_does_not_block(self):
        self.auth(self.recep)
        first=self.client.post('/api/v1/agenda-resources/holds/',self.hold_data(),format='json')
        self.assertEqual(first.status_code,201,first.data)
        SlotHold.objects.update(expires_at=timezone.now()-timedelta(seconds=1))
        second=self.client.post('/api/v1/agenda-resources/holds/',self.hold_data(),format='json')
        self.assertEqual(second.status_code,201,second.data)

    def test_held_slot_can_be_confirmed_and_is_consumed(self):
        self.auth(self.recep)
        hold=self.client.post('/api/v1/agenda-resources/holds/',self.hold_data(),format='json')
        self.assertEqual(hold.status_code,201,hold.data)
        booking=self.client.post('/api/v1/bookings/',self.booking_data(hold_token=hold.data['token']),format='json')
        self.assertEqual(booking.status_code,201,booking.data)
        self.assertIsNotNone(SlotHold.objects.get(pk=hold.data['token']).consumed_at)

    def test_cannot_confirm_other_users_hold(self):
        self.auth(self.recep)
        hold=self.client.post('/api/v1/agenda-resources/holds/',self.hold_data(),format='json')
        self.assertEqual(hold.status_code,201)
        self.auth(self.admin)
        booking=self.client.post('/api/v1/bookings/',self.booking_data(hold_token=hold.data['token']),format='json')
        self.assertEqual(booking.status_code,400)

    def test_chair_booking_creates_allocation(self):
        self.auth(self.admin)
        self.assertEqual(self.client.post('/api/v1/agenda-resources/assignments/',self.assignment(),format='json').status_code,201)
        self.assertEqual(self.client.patch('/api/v1/agenda-resources/settings/',{'branch':str(self.branch.pk),'use_chairs':True},format='json').status_code,200)
        self.auth(self.recep)
        payload=self.hold_data(chair=str(self.chair.pk))
        h=self.client.post('/api/v1/agenda-resources/holds/',payload,format='json')
        self.assertEqual(h.status_code,201,h.data)
        b=self.client.post('/api/v1/bookings/',self.booking_data(chair=str(self.chair.pk),hold_token=h.data['token']),format='json')
        self.assertEqual(b.status_code,201,b.data)
        self.assertEqual(AppointmentChair.objects.count(),1)
        self.assertEqual(AppointmentChair.objects.first().chair_id,self.chair.id)

    def test_cannot_disable_chairs_with_future_booking(self):
        self.test_chair_booking_creates_allocation()
        self.auth(self.admin)
        r=self.client.patch('/api/v1/agenda-resources/settings/',{'branch':str(self.branch.pk),'use_chairs':False},format='json')
        self.assertEqual(r.status_code,400,r.data)

    def test_dentist_can_read_own_journey_but_cannot_edit(self):
        self.auth(self.dentist)
        r=self.client.get('/api/v1/agenda-resources/my-schedules/',{'branch':str(self.branch.pk)})
        self.assertEqual(r.status_code,200,r.data)
        self.assertEqual(len(r.data),1)
        blocked=self.client.post('/api/v1/schedule-management/schedules/',{
            'branch':str(self.branch.pk),'professional':str(self.prof.pk),
            'weekday':1,'start_time':'09:00','end_time':'13:00','valid_from':'2030-01-01',
        },format='json')
        self.assertEqual(blocked.status_code,403)

    def test_calendar_shows_no_schedule_and_available(self):
        self.auth(self.recep)
        monday=self.client.get('/api/v1/agenda-resources/availability/',{
            'branch':str(self.branch.pk),'professional':str(self.prof.pk),'date':'2030-01-07','duration':30,
        })
        self.assertEqual(monday.status_code,200,monday.data)
        self.assertTrue(monday.data['has_schedule'])
        self.assertGreater(monday.data['total_slots'],0)
        tuesday=self.client.get('/api/v1/agenda-resources/availability/',{
            'branch':str(self.branch.pk),'professional':str(self.prof.pk),'date':'2030-01-08','duration':30,
        })
        self.assertEqual(tuesday.status_code,200,tuesday.data)
        self.assertFalse(tuesday.data['has_schedule'])


    def test_reschedule_moves_chair_occupancy(self):
        self.auth(self.admin)
        r=self.client.post('/api/v1/agenda-resources/assignments/',self.assignment(),format='json')
        self.assertEqual(r.status_code,201,r.data)
        r=self.client.patch('/api/v1/agenda-resources/settings/',
            {'branch':str(self.branch.pk),'use_chairs':True},format='json')
        self.assertEqual(r.status_code,200,r.data)
        self.auth(self.recep)
        hold=self.client.post('/api/v1/agenda-resources/holds/',
            self.hold_data(chair=str(self.chair.pk)),format='json')
        self.assertEqual(hold.status_code,201,hold.data)
        booking=self.client.post('/api/v1/bookings/',
            self.booking_data(chair=str(self.chair.pk),hold_token=hold.data['token']),format='json')
        self.assertEqual(booking.status_code,201,booking.data)
        booking_id=booking.data['id']
        new_start=at(9,30)
        new_end=at(10)
        moved_hold=self.client.post('/api/v1/agenda-resources/holds/',{
            'branch':str(self.branch.pk),'professional':str(self.prof.pk),
            'booking':str(booking_id),'chair':str(self.chair.pk),
            'start_at':new_start.isoformat(),'end_at':new_end.isoformat(),
        },format='json')
        self.assertEqual(moved_hold.status_code,201,moved_hold.data)
        moved=self.client.patch(f'/api/v1/bookings/{booking_id}/',{
            'start_at':new_start.isoformat(),'end_at':new_end.isoformat(),
            'chair':str(self.chair.pk),'hold_token':moved_hold.data['token'],
        },format='json')
        self.assertEqual(moved.status_code,200,moved.data)
        allocation=AppointmentChair.objects.get(appointment_id=booking_id)
        self.assertEqual(allocation.start_at,new_start)
        self.assertEqual(allocation.end_at,new_end)
        self.assertTrue(allocation.is_active)

    def test_cancel_booking_releases_chair(self):
        self.auth(self.admin)
        r=self.client.post('/api/v1/agenda-resources/assignments/',self.assignment(),format='json')
        self.assertEqual(r.status_code,201,r.data)
        r=self.client.patch('/api/v1/agenda-resources/settings/',
            {'branch':str(self.branch.pk),'use_chairs':True},format='json')
        self.assertEqual(r.status_code,200,r.data)
        self.auth(self.recep)
        hold=self.client.post('/api/v1/agenda-resources/holds/',
            self.hold_data(chair=str(self.chair.pk)),format='json')
        self.assertEqual(hold.status_code,201,hold.data)
        booking=self.client.post('/api/v1/bookings/',
            self.booking_data(chair=str(self.chair.pk),hold_token=hold.data['token']),format='json')
        self.assertEqual(booking.status_code,201,booking.data)
        booking_id=booking.data['id']
        r=self.client.post(f'/api/v1/bookings/{booking_id}/cancel/',
            {'cancellation_reason':'Cambio de fecha solicitado'},format='json')
        self.assertEqual(r.status_code,200,r.data)
        self.assertFalse(AppointmentChair.objects.get(appointment_id=booking_id).is_active)

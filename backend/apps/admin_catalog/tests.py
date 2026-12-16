"""Controles de seguridad multi-clínica y reglas de aranceles (datos ficticios)."""
from datetime import timedelta
from django.contrib.auth import get_user_model
from django.urls import reverse
from django.utils import timezone
from rest_framework.test import APITestCase

from apps.accounts.models import Membership, MembershipBranch, MembershipRole, Role
from apps.organizations.models import Branch, Organization
from apps.professionals.models import Professional, Specialty
from apps.administration.models import AdministrationEvent
from .models import CatalogService, CatalogTariff


class CatalogAdministrationTests(APITestCase):
    def setUp(self):
        User = get_user_model()
        self.root = User.objects.create_superuser(
            username='catalog_root', email='catroot@example.test', password='SuperPass123!')
        self.admin = User.objects.create_user(
            username='catalog_admin', email='catadmin@example.test', password='SuperPass123!')
        self.other_admin = User.objects.create_user(
            username='catalog_other_admin', email='catother@example.test', password='SuperPass123!')
        self.recep = User.objects.create_user(
            username='catalog_recep', email='catrecep@example.test', password='SuperPass123!')
        self.dentist = User.objects.create_user(
            username='catalog_dentist', email='catdentist@example.test', password='SuperPass123!')
        self.org = Organization.objects.create(name='Prueba clínica principal', tax_id='99551111-1')
        self.other_org = Organization.objects.create(name='Prueba clínica ajena', tax_id='99551111-2')
        self.branch = Branch.objects.create(organization=self.org, name='Central', code='CT1')
        self.other_branch = Branch.objects.create(organization=self.other_org, name='Otra', code='CT2')
        self.role_admin = Role.objects.create(code='ADMIN', name='Administrador')
        self.role_recep = Role.objects.create(code='RECEPTION', name='Recepción')
        self.role_dentist = Role.objects.create(code='DENTIST', name='Odontólogo')
        self._member(self.admin, self.org, self.branch, self.role_admin)
        self._member(self.other_admin, self.other_org, self.other_branch, self.role_admin)
        self._member(self.recep, self.org, self.branch, self.role_recep)
        self._member(self.dentist, self.org, self.branch, self.role_dentist)
        self.specialty = Specialty.objects.create(code='TEST-CAT', name='Especialidad prueba', description='Ficticia')
        self.service = CatalogService.objects.create(organization=self.org, code='PROF-01', name='Profilaxis', category='Preventiva')
        self.foreign_service = CatalogService.objects.create(organization=self.other_org, code='PROF-01', name='Profilaxis externa')

    def _member(self, user, org, branch, role):
        m = Membership.objects.create(user=user, organization=org, all_branches_access=False)
        MembershipRole.objects.create(membership=m, role=role)
        MembershipBranch.objects.create(membership=m, branch=branch)
        return m

    def _url(self, name, pk=None, org=None):
        return reverse(name, args=[pk] if pk else []) + '?organization=' + str(org or self.org.pk)

    def _as(self, user):
        self.client.force_authenticate(user=user)

    def test_admin_lists_existing_dentist_account_without_profile(self):
        self._as(self.admin)
        r = self.client.get(self._url('catalog-professionals'))
        self.assertEqual(r.status_code, 200, r.data)
        self.assertEqual(len(r.data['results']), 1)
        self.assertIsNone(r.data['results'][0]['professional_id'])

    def test_reception_cannot_read_catalog(self):
        self._as(self.recep)
        r = self.client.get(self._url('catalog-services'))
        self.assertIn(r.status_code, (403, 404))

    def test_admin_cannot_read_or_edit_other_clinic_catalog(self):
        self._as(self.admin)
        self.assertEqual(self.client.get(self._url('catalog-services', org=self.other_org.pk)).status_code, 404)
        r = self.client.patch(self._url('catalog-service-detail', pk=self.foreign_service.pk),
                              {'name': 'Ataque'}, format='json')
        self.assertEqual(r.status_code, 404)
        self.foreign_service.refresh_from_db()
        self.assertEqual(self.foreign_service.name, 'Profilaxis externa')

    def test_admin_creates_service_in_own_clinic(self):
        self._as(self.admin)
        r = self.client.post(reverse('catalog-services'), {
            'organization': str(self.org.pk), 'code': 'ORT-01', 'name': 'Control ortodoncia',
            'category': 'Ortodoncia', 'default_duration_minutes': 30}, format='json')
        self.assertEqual(r.status_code, 201, r.data)
        self.assertEqual(r.data['code'], 'ORT-01')
        self.assertEqual(AdministrationEvent.objects.filter(organization=self.org).count(), 1)

    def test_duplicate_service_code_in_same_clinic_rejected(self):
        self._as(self.admin)
        r = self.client.post(reverse('catalog-services'), {'organization': str(self.org.pk),
            'code': 'PROF-01', 'name': 'Duplicado'}, format='json')
        self.assertEqual(r.status_code, 400)

    def test_same_service_code_can_exist_in_two_clinics(self):
        self.assertEqual(CatalogService.objects.filter(code='PROF-01').count(), 2)

    def test_foreign_branch_price_rejected(self):
        self._as(self.admin)
        r = self.client.post(reverse('catalog-tariffs'), {
            'organization': str(self.org.pk), 'service': str(self.service.pk),
            'branch': str(self.other_branch.pk), 'price_clp': 35000,
            'valid_from': timezone.localdate().isoformat()}, format='json')
        self.assertEqual(r.status_code, 400)

    def test_valid_price_in_clp(self):
        self._as(self.admin)
        r = self.client.post(reverse('catalog-tariffs'), {
            'organization': str(self.org.pk), 'service': str(self.service.pk),
            'branch': str(self.branch.pk), 'price_clp': 45000,
            'valid_from': timezone.localdate().isoformat()}, format='json')
        self.assertEqual(r.status_code, 201, r.data)
        self.assertEqual(r.data['price_clp'], 45000)
        self.assertEqual(CatalogTariff.objects.count(), 1)

    def test_negative_and_fractional_prices_rejected(self):
        self._as(self.admin)
        for value in (-1, 10.5, '12000'):
            r = self.client.post(reverse('catalog-tariffs'), {
                'organization': str(self.org.pk), 'service': str(self.service.pk),
                'branch': str(self.branch.pk), 'price_clp': value,
                'valid_from': timezone.localdate().isoformat()}, format='json')
            self.assertEqual(r.status_code, 400)
        self.assertEqual(CatalogTariff.objects.count(), 0)

    def test_same_date_collision_rejected(self):
        today = timezone.localdate()
        CatalogTariff.objects.create(service=self.service, branch=self.branch, price_clp=25000, valid_from=today)
        self._as(self.admin)
        r = self.client.post(reverse('catalog-tariffs'), {
            'organization': str(self.org.pk), 'service': str(self.service.pk),
            'branch': str(self.branch.pk), 'price_clp': 30000, 'valid_from': today.isoformat()}, format='json')
        self.assertEqual(r.status_code, 400)
        self.assertEqual(CatalogTariff.objects.count(), 1)

    def test_price_revision_preserves_previous_price(self):
        today = timezone.localdate()
        old = CatalogTariff.objects.create(service=self.service, branch=self.branch,
            price_clp=25000, valid_from=today)
        tomorrow = today + timedelta(days=1)
        self._as(self.admin)
        r = self.client.post(reverse('catalog-tariffs'), {
            'organization': str(self.org.pk), 'service': str(self.service.pk),
            'branch': str(self.branch.pk), 'price_clp': 30000,
            'valid_from': tomorrow.isoformat(), 'replace_previous': True}, format='json')
        self.assertEqual(r.status_code, 201, r.data)
        old.refresh_from_db()
        self.assertEqual(old.price_clp, 25000)
        self.assertEqual(old.valid_until, today)

    def test_tariff_price_cannot_be_rewritten_via_patch(self):
        row = CatalogTariff.objects.create(service=self.service, branch=self.branch,
            price_clp=25000, valid_from=timezone.localdate())
        self._as(self.admin)
        r = self.client.patch(self._url('catalog-tariff-detail', row.pk), {'price_clp': 50}, format='json')
        self.assertEqual(r.status_code, 400)
        row.refresh_from_db()
        self.assertEqual(row.price_clp, 25000)

    def test_clinic_admin_cannot_create_global_specialty(self):
        self._as(self.admin)
        r = self.client.post(self._url('catalog-specialties'), {'code': 'NUEVA', 'name': 'Naciente'}, format='json')
        self.assertEqual(r.status_code, 403)

    def test_root_can_create_global_specialty(self):
        self._as(self.root)
        r = self.client.post(reverse('catalog-specialties'), {
            'organization': str(self.org.pk), 'code': 'PEDIA-TEST', 'name': 'Odontopediatría ficticia', 'description': 'Solo prueba'}, format='json')
        self.assertEqual(r.status_code, 201, r.data)
        self.assertTrue(Specialty.objects.filter(code='PEDIA-TEST').exists())

    def test_clinic_admin_cannot_change_shared_professional_profile(self):
        self._member(self.dentist, self.other_org, self.other_branch, self.role_dentist)
        p = Professional.objects.create(user=self.dentist, rut='11.111.111-1',
            profession='Cirujano dentista', registration_number='REG-TEST', is_active=True)
        self._as(self.admin)
        r = self.client.patch(self._url('catalog-professional-detail', p.pk),
                              {'profession': 'Otro'}, format='json')
        self.assertEqual(r.status_code, 403)

    def test_dentist_profile_links_existing_membership_and_specialty(self):
        self._as(self.admin)
        r = self.client.post(reverse('catalog-professionals'), {
            'organization': str(self.org.pk), 'user': str(self.dentist.pk),
            'rut': '12.345.678-5', 'profession': 'Cirujano dentista',
            'registration_number': 'RN-TEST-001', 'specialties': [str(self.specialty.pk)],
            'branches': [str(self.branch.pk)], 'all_branches_access': False,
        }, format='json')
        self.assertEqual(r.status_code, 201, r.data)
        p = Professional.objects.get(user=self.dentist)
        self.assertTrue(p.specialties.filter(pk=self.specialty.pk).exists())
        self.assertEqual(r.data['branches'], [str(self.branch.pk)])
        self.assertEqual(r.data['professional_id'], str(p.pk))
        self.assertEqual(AdministrationEvent.objects.count(), 1)

    def test_profile_creation_rejects_shared_user_for_clinic_admin(self):
        self._member(self.dentist, self.other_org, self.other_branch, self.role_dentist)
        self._as(self.admin)
        r = self.client.post(reverse('catalog-professionals'), {
            'organization': str(self.org.pk), 'user': str(self.dentist.pk),
            'rut': '12.345.678-5', 'profession': 'Cirujano dentista',
            'registration_number': 'RN-TEST-002', 'specialties': [],
            'branches': [str(self.branch.pk)], 'all_branches_access': False,
        }, format='json')
        self.assertEqual(r.status_code, 403)
        self.assertFalse(Professional.objects.filter(user=self.dentist).exists())

    def test_cannot_activate_foreign_user_as_professional(self):
        self._as(self.admin)
        r = self.client.post(reverse('catalog-professionals'), {
            'organization': str(self.org.pk), 'user': str(self.other_admin.pk),
            'rut': '12.345.678-5', 'profession': 'Cirujano dentista',
            'branches': [str(self.branch.pk)], 'all_branches_access': False,
            'specialties': []}, format='json')
        self.assertEqual(r.status_code, 400)
        self.assertFalse(Professional.objects.filter(user=self.other_admin).exists())

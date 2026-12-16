"""Pruebas de aislamiento y protección de privilegios del panel de administración."""
from django.contrib.auth import get_user_model
from django.urls import reverse
from rest_framework.test import APITestCase
from apps.accounts.models import Membership, MembershipBranch, MembershipRole, Role
from apps.organizations.models import Branch, Organization
from .models import AdministrationEvent


class AdministrationTests(APITestCase):
    def setUp(self):
        User = get_user_model()
        self.root = User.objects.create_superuser(username='admin_root_v1', email='admroot@example.test', password='SuperPass123!')
        self.admin = User.objects.create_user(username='admin_v1', email='adminv1@example.test', password='SuperPass123!')
        self.admin_b = User.objects.create_user(username='admin_b_v1', email='adminbv1@example.test', password='SuperPass123!')
        self.reception = User.objects.create_user(username='recep_v1', email='recepv1@example.test', password='SuperPass123!')
        self.org = Organization.objects.create(name='Clínica norte V1', tax_id='99110000-1')
        self.org_b = Organization.objects.create(name='Clínica sur V1', tax_id='99110000-2')
        self.branch = Branch.objects.create(organization=self.org, name='Casa matriz', code='AM1')
        self.branch_b = Branch.objects.create(organization=self.org_b, name='Sur', code='AM2')
        self.admin_role = Role.objects.create(code='ADMIN', name='Administrador')
        self.reception_role = Role.objects.create(code='RECEPTION', name='Recepción')
        self.dentist_role = Role.objects.create(code='DENTIST', name='Odontólogo')
        self._join(self.admin, self.org, self.branch, self.admin_role)
        self._join(self.admin_b, self.org_b, self.branch_b, self.admin_role)
        self._join(self.reception, self.org, self.branch, self.reception_role)

    def _join(self, user, org, branch, role):
        m = Membership.objects.create(user=user, organization=org, all_branches_access=False)
        MembershipRole.objects.create(membership=m, role=role)
        MembershipBranch.objects.create(membership=m, branch=branch)
        return m

    def _url(self, name, org=None, pk=None):
        url = reverse(name, args=[pk] if pk else [])
        return url + (f'?organization={org or self.org.pk}' if org or name not in ('admin-organizations',) else '')

    def _as(self, user):
        self.client.force_authenticate(user=user)

    def test_clinic_admin_sees_only_own_organization(self):
        self._as(self.admin)
        r = self.client.get(reverse('admin-overview'))
        self.assertEqual(r.status_code, 200, r.data)
        self.assertEqual(len(r.data['organizations']), 1)
        self.assertEqual(r.data['organizations'][0]['id'], str(self.org.pk))
        self.assertNotIn('password', str(r.data))

    def test_clinic_admin_cannot_read_foreign_organization(self):
        self._as(self.admin)
        r = self.client.get(self._url('admin-users', self.org_b.pk))
        self.assertEqual(r.status_code, 404)
        self.assertEqual(self.client.patch(reverse('admin-branch-detail', args=[self.branch_b.pk]),
                                           {'name': 'Hack'}, format='json').status_code, 404)

    def test_reception_cannot_use_administration(self):
        self._as(self.reception)
        self.assertIn(self.client.get(reverse('admin-overview')).status_code, [403,404])
        self.assertEqual(self.client.post(reverse('admin-branches'),
                         {'organization': str(self.org.pk), 'name':'Falsa', 'code':'FA'}, format='json').status_code, 404)

    def test_admin_can_create_user_with_limited_permissions(self):
        self._as(self.admin)
        data = {'organization': str(self.org.pk), 'username': 'reception_new_v1',
                'email':'new_recep@example.test', 'password':'SuperPass123!',
                'roles':['RECEPTION'], 'branches':[str(self.branch.pk)], 'all_branches_access':False,
                'first_name':'Ana', 'last_name':'Prueba'}
        r = self.client.post(reverse('admin-users'), data, format='json')
        self.assertEqual(r.status_code, 201, r.data)
        self.assertEqual(r.data['roles'], ['RECEPTION'])
        self.assertNotIn('password', r.data)
        self.assertEqual(AdministrationEvent.objects.count(), 1)
        self.assertTrue(get_user_model().objects.get(username='reception_new_v1').check_password(data['password']))

    def test_admin_cannot_grant_admin(self):
        self._as(self.admin)
        data = {'organization': str(self.org.pk), 'username': 'escalation_v1',
                'email':'escalation@example.test', 'password':'SuperPass123!',
                'roles':['ADMIN'], 'branches':[str(self.branch.pk)], 'all_branches_access':False}
        r = self.client.post(reverse('admin-users'), data, format='json')
        self.assertEqual(r.status_code, 400)
        self.assertFalse(get_user_model().objects.filter(username='escalation_v1').exists())

    def test_admin_cannot_modify_self_or_superuser(self):
        self._as(self.admin)
        r = self.client.patch(self._url('admin-user-detail', pk=self.admin.pk), {'is_active':False}, format='json')
        self.assertEqual(r.status_code, 403)
        self.assertTrue(get_user_model().objects.get(pk=self.admin.pk).is_active)

    def test_admin_cannot_create_organizations(self):
        self._as(self.admin)
        r = self.client.post(reverse('admin-organizations'), {'name':'Otra', 'tax_id':'99110000-3'}, format='json')
        self.assertEqual(r.status_code, 403)

    def test_admin_can_create_and_edit_branch(self):
        self._as(self.admin)
        r = self.client.post(reverse('admin-branches'),
                             {'organization':str(self.org.pk), 'name':'Norte', 'code':'AM3'},format='json')
        self.assertEqual(r.status_code, 201, r.data)
        second = self.client.patch(reverse('admin-branch-detail', args=[r.data['id']]),
                                   {'name':'Nuevo Norte'}, format='json')
        self.assertEqual(second.status_code, 200, second.data)
        self.assertEqual(AdministrationEvent.objects.count(), 2)

    def test_root_can_create_organization(self):
        self._as(self.root)
        r = self.client.post(reverse('admin-organizations'),
                             {'name':'Clínica tercera', 'tax_id':'99110000-4'},format='json')
        self.assertEqual(r.status_code, 201, r.data)
        self.assertEqual(Organization.objects.count(), 3)

    def test_root_can_assign_admin_to_new_user(self):
        self._as(self.root)
        data = {'organization': str(self.org.pk), 'username': 'new_admin_v1',
                'email':'newadm@example.test', 'password':'SuperPass123!',
                'roles':['ADMIN'], 'branches':[], 'all_branches_access':True}
        r = self.client.post(reverse('admin-users'), data, format='json')
        self.assertEqual(r.status_code, 201, r.data)
        self.assertEqual(r.data['roles'], ['ADMIN'])
        self.assertFalse(get_user_model().objects.get(username='new_admin_v1').is_superuser)

    def test_cannot_assign_foreign_branch(self):
        self._as(self.admin)
        data = {'organization': str(self.org.pk), 'username': 'wrong_branch_v1',
                'email':'wrongbr@example.test', 'password':'SuperPass123!',
                'roles':['RECEPTION'], 'branches':[str(self.branch_b.pk)], 'all_branches_access':False}
        r = self.client.post(reverse('admin-users'), data, format='json')
        self.assertEqual(r.status_code, 400)

    def test_audit_is_scoped(self):
        self._as(self.admin)
        self.client.post(reverse('admin-branches'),
                          {'organization':str(self.org.pk), 'name':'Auditar', 'code':'AUD'},format='json')
        r = self.client.get(self._url('admin-events'))
        self.assertEqual(r.status_code, 200)
        self.assertEqual(len(r.data['results']), 1)
        self.assertEqual(r.data['results'][0]['actor'], self.admin.username)

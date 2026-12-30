"""Pruebas de integración Administración 1.1 -> Presupuestos 1.1.

Se reutiliza el fixture existente para respetar la autorización clínica real.
"""
from datetime import timedelta

from django.utils import timezone
from rest_framework.test import APITestCase

from apps.admin_catalog.models import CatalogService, CatalogTariff
from apps.estimates import tests as estimates_tests
from apps.estimates.models import Estimate, EstimateEvent, EstimateLine


class TariffIntegrationTests(APITestCase):
    setUp = estimates_tests.EstimateTests.setUp
    _membership = estimates_tests.EstimateTests._membership
    call = estimates_tests.EstimateTests.call
    create = estimates_tests.EstimateTests.create
    edit = estimates_tests.EstimateTests.edit
    issue = estimates_tests.EstimateTests.issue

    def make_tariff(self, *, org=None, branch=None, price=45000, start=None, end=None,
                    active=True, service_active=True, code='PREV-01'):
        org = org or self.org
        branch = branch or self.branch
        service = CatalogService.objects.create(
            organization=org, code=code, name='Control preventivo',
            is_active=service_active)
        tariff = CatalogTariff.objects.create(
            service=service, branch=branch, price_clp=price,
            valid_from=start or timezone.localdate(), valid_until=end,
            is_active=active)
        return tariff

    def catalog(self, *, user=None, patient=None, branch=None):
        return self.call('GET', 'tariff-catalog', user=user, patient=patient, branch=branch)

    def apply(self, quote, tariff, *, user=None, patient=None, branch=None, line=None, version=None):
        return self.call('POST', 'apply-tariff', {
            'expected_version': quote['version'] if version is None else version,
            'line_id': line or quote['lines'][0]['id'], 'tariff_id': str(tariff.pk),
        }, user=user, patient=patient, branch=branch, estimate=quote['id'])

    def test_catalog_only_shows_current_clinic_and_valid_prices(self):
        allowed = self.make_tariff()
        self.make_tariff(org=self.other_org, branch=self.foreign_branch, code='EXTERNO')
        self.make_tariff(code='FUTURO', start=timezone.localdate()+timedelta(days=5))
        self.make_tariff(code='INACTIVO', active=False)
        self.make_tariff(code='SERV-OFF', service_active=False)
        r = self.catalog()
        self.assertEqual(r.status_code, 200, r.data)
        self.assertEqual([x['id'] for x in r.data['results']], [str(allowed.pk)])
        self.assertIn('no-store', r['Cache-Control'])

    def test_applies_server_price_to_only_selected_line_and_audits_source(self):
        tariff = self.make_tariff(price=45000)
        quote = self.create()
        r = self.apply(quote, tariff)
        self.assertEqual(r.status_code, 200, r.data)
        self.assertEqual([x['unit_price'] for x in r.data['lines']], [45000, 0])
        self.assertEqual(r.data['subtotal'], 45000)
        self.assertEqual(r.data['total'], 45000)
        self.assertEqual(r.data['version'], 1)
        event = EstimateEvent.objects.filter(estimate_id=quote['id']).last()
        self.assertEqual(event.snapshot['source'], 'CATALOG_TARIFF')
        self.assertEqual(event.snapshot['tariff_id'], str(tariff.pk))
        self.assertEqual(event.snapshot['new_unit_price_clp'], 45000)

    def test_stale_version_returns_conflict_and_no_extra_event(self):
        tariff = self.make_tariff()
        quote = self.create()
        self.assertEqual(self.apply(quote, tariff).status_code, 200)
        stale = self.apply(quote, tariff)
        self.assertEqual(stale.status_code, 409)
        self.assertEqual(EstimateEvent.objects.filter(estimate_id=quote['id']).count(), 2)

    def test_emitted_budget_cannot_be_repriced(self):
        tariff = self.make_tariff()
        quote = self.edit(self.create()).data
        issued = self.issue(quote).data
        r = self.apply(issued, tariff)
        self.assertEqual(r.status_code, 400)
        self.assertEqual(Estimate.objects.get(pk=issued['id']).total, 70000)

    def test_wrong_clinic_and_inactive_tariffs_cannot_be_applied(self):
        quote = self.create()
        foreign = self.make_tariff(org=self.other_org, branch=self.foreign_branch, code='OTRO')
        self.assertEqual(self.apply(quote, foreign).status_code, 400)
        disabled = self.make_tariff(code='NOACT', active=False)
        self.assertEqual(self.apply(quote, disabled).status_code, 400)
        expired = self.make_tariff(code='VENC', start=timezone.localdate()-timedelta(days=10),
                                   end=timezone.localdate()-timedelta(days=1))
        self.assertEqual(self.apply(quote, expired).status_code, 400)
        self.assertEqual(EstimateLine.objects.filter(estimate_id=quote['id'], unit_price__gt=0).count(), 0)

    def test_patient_and_line_scope_checked(self):
        tariff = self.make_tariff()
        quote = self.create()
        unauthorized = self.apply(quote, tariff, user=self.other)
        self.assertIn(unauthorized.status_code, (403, 404))
        other_quote = self.create()
        r = self.apply(quote, tariff, line=other_quote['lines'][0]['id'])
        self.assertEqual(r.status_code, 404)

    def test_overlapping_active_tariffs_rejected(self):
        tariff = self.make_tariff()
        CatalogTariff.objects.create(service=tariff.service, branch=self.branch,
            price_clp=55000, valid_from=timezone.localdate()-timedelta(days=1))
        self.assertEqual(self.catalog().data['results'], [])
        quote = self.create()
        self.assertEqual(self.apply(quote, tariff).status_code, 400)

    def test_price_snapshot_is_not_changed_by_later_catalog_modification(self):
        tariff = self.make_tariff()
        quote = self.create()
        priced = self.apply(quote, tariff).data
        self.assertEqual(priced['lines'][0]['unit_price'], 45000)
        tariff.price_clp = 95000
        tariff.save(update_fields=['price_clp'])
        after = self.call('GET', 'detail', estimate=quote['id']).data
        self.assertEqual(after['lines'][0]['unit_price'], 45000)
        self.assertEqual(after['events'][-1]['snapshot']['new_unit_price_clp'], 45000)

    def test_reject_price_that_would_make_discount_invalid(self):
        tariff = self.make_tariff(price=10000)
        quote = self.edit(self.create(), prices=(50000, 30000), discount=60000).data
        result = self.apply(quote, tariff)
        self.assertEqual(result.status_code, 400)
        self.assertEqual(Estimate.objects.get(pk=quote['id']).total, 20000)

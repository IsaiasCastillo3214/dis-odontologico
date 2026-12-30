"""Integración de aranceles con borradores de presupuestos.

La prestación del catálogo se elige explícitamente para evitar asociar por texto
procedimientos clínicos parecidos. La aplicación guarda el precio en la línea y
la referencia completa al arancel en la bitácora; nunca sincroniza precios futuros.
"""
from django.db import transaction
from django.utils import timezone
from rest_framework.exceptions import NotFound, ValidationError
from rest_framework.response import Response

from apps.admin_catalog.models import CatalogTariff
from .models import EstimateLine
from .views import (
    EstimateBase, MAX_UNIT, _context, _get, _keys, _uuid, _conflict,
    _totals, _event, _serialize,
)


def _effective_tariffs(branch, *, lock=False):
    from django.db.models import Q
    today = timezone.localdate()
    rows = CatalogTariff.objects
    if lock:
        rows = rows.select_for_update()
    return (rows.select_related('service')
            .filter(branch=branch, is_active=True, service__is_active=True,
                    service__organization_id=branch.organization_id,
                    valid_from__lte=today)
            .filter(Q(valid_until__isnull=True) | Q(valid_until__gte=today)))


class EstimateTariffCatalogView(EstimateBase):
    """Solo muestra aranceles vigentes de la sucursal autorizada para el paciente."""
    def get(self, request, patient_id):
        branch, _patient = _context(request, patient_id)
        rows = list(_effective_tariffs(branch).order_by('service__name', 'service__code', 'id')[:1001])
        if len(rows) > 1000:
            raise ValidationError({'detail': 'El catálogo supera 1000 aranceles; solicite paginación.'})
        counts = {}
        for tariff in rows:
            counts[tariff.service_id] = counts.get(tariff.service_id, 0) + 1
        # Múltiples precios simultáneos para la misma prestación son ambiguos.
        # No sugerir un precio hasta corregir el catálogo.
        return Response({'as_of': timezone.localdate().isoformat(), 'results': [
            {
                'id': str(t.pk), 'service_id': str(t.service_id),
                'service_code': t.service.code, 'service_name': t.service.name,
                'price_clp': t.price_clp, 'valid_from': t.valid_from.isoformat(),
                'valid_until': t.valid_until.isoformat() if t.valid_until else None,
            }
            for t in rows if counts[t.service_id] == 1 and 0 < t.price_clp <= MAX_UNIT
        ]})


class EstimateApplyTariffView(EstimateBase):
    """Aplica un precio vigente en servidor sobre una línea del BORRADOR."""
    def post(self, request, patient_id, estimate_id):
        branch, patient = _context(request, patient_id)
        data = request.data
        _keys(data, {'expected_version', 'line_id', 'tariff_id'})
        line_id = _uuid(data.get('line_id'), 'line_id')
        tariff_id = _uuid(data.get('tariff_id'), 'tariff_id')

        with transaction.atomic():
            estimate = _get(estimate_id, patient, branch, lock=True)
            conflict = _conflict(estimate, data.get('expected_version'))
            if conflict:
                return conflict
            if estimate.status != 'DRAFT':
                raise ValidationError({'status': 'Solo puede aplicar aranceles a borradores.'})
            line = (EstimateLine.objects.select_for_update()
                    .filter(pk=line_id, estimate=estimate).first())
            if line is None:
                raise NotFound('La línea no pertenece al presupuesto.')

            tariff = _effective_tariffs(branch, lock=True).filter(pk=tariff_id).first()
            if tariff is None:
                raise ValidationError({'tariff_id': 'El arancel no está vigente en esta sucursal.'})
            if not 0 < tariff.price_clp <= MAX_UNIT:
                raise ValidationError({'price_clp': 'El precio del arancel está fuera de rango.'})
            if _effective_tariffs(branch).filter(service_id=tariff.service_id).count() != 1:
                raise ValidationError({'tariff_id': 'Existen aranceles vigentes superpuestos para la prestación.'})

            previous_price = line.unit_price
            line.unit_price = tariff.price_clp
            lines = list(estimate.lines.select_for_update())
            for row in lines:
                if row.pk == line.pk:
                    row.unit_price = tariff.price_clp
            subtotal, total = _totals(lines, estimate.discount_amount)
            line.save(update_fields=['unit_price'])
            estimate.subtotal, estimate.total = subtotal, total
            estimate.version += 1
            estimate.save(update_fields=['subtotal', 'total', 'version', 'updated_at'])
            _event(estimate, 'UPDATED', request.user,
                   f'Arancel aplicado a procedimiento desde catálogo: {tariff.service.code}.',
                   before='DRAFT', after='DRAFT', extra={
                       'source': 'CATALOG_TARIFF',
                       'line_id': str(line.pk),
                       'old_unit_price_clp': previous_price,
                       'new_unit_price_clp': tariff.price_clp,
                       'service_id': str(tariff.service_id),
                       'service_code': tariff.service.code,
                       'service_name': tariff.service.name,
                       'tariff_id': str(tariff.pk),
                       'tariff_valid_from': tariff.valid_from.isoformat(),
                       'tariff_valid_until': tariff.valid_until.isoformat() if tariff.valid_until else None,
                       'applied_on': timezone.localdate().isoformat(),
                   })
            return Response(_serialize(estimate))

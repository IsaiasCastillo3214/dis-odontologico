"""Presupuestos V1: autorización clínica, dinero entero, instantáneas y auditoría.

No procesa pagos ni simula aceptación firmada por el paciente.
"""
from datetime import date, timedelta
from uuid import UUID

from django.db import transaction
from django.utils import timezone
from rest_framework.exceptions import NotFound, ValidationError
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.clinical.permissions import resolve_branch, get_authorized_patient
from apps.treatment.models import TreatmentPlan, TreatmentItem
from .models import Estimate, EstimateLine, EstimateEvent, EstimateSequence

MAX_UNIT = 1000000000
MAX_TOTAL = 2000000000


def _keys(data, accepted):
    if not isinstance(data, dict):
        raise ValidationError({'detail': 'El cuerpo debe ser un objeto JSON.'})
    extra = set(data) - set(accepted)
    if extra:
        raise ValidationError({'fields': 'Campos no admitidos: ' + ', '.join(sorted(extra))})


def _uuid(value, name):
    try:
        return UUID(str(value))
    except (TypeError, ValueError, AttributeError) as exc:
        raise ValidationError({name: 'Identificador inválido.'}) from exc


def _int(value, name, low, high):
    if type(value) is not int or not low <= value <= high:
        raise ValidationError({name: f'Debe ser un entero entre {low} y {high}.'})
    return value


def _string(value, name, maxlen, minlen=0):
    if not isinstance(value, str):
        raise ValidationError({name: 'Debe ingresar texto.'})
    value = value.strip()
    if not minlen <= len(value) <= maxlen:
        raise ValidationError({name: f'Debe contener entre {minlen} y {maxlen} caracteres.'})
    return value


def _date(value):
    if not isinstance(value, str):
        raise ValidationError({'valid_until': 'Indique una fecha AAAA-MM-DD.'})
    try:
        parsed = date.fromisoformat(value)
        if parsed.isoformat() != value:
            raise ValueError('Formato incorrecto')
    except ValueError as exc:
        raise ValidationError({'valid_until': 'Indique una fecha AAAA-MM-DD válida.'}) from exc
    if parsed < timezone.localdate() or parsed > timezone.localdate() + timedelta(days=366):
        raise ValidationError({'valid_until': 'Vigencia permitida: hoy hasta 366 días.'})
    return parsed


def _context(request, patient_id):
    branch = resolve_branch(request)
    patient = get_authorized_patient(request.user, branch, patient_id)
    return branch, patient


def _get(estimate_id, patient, branch, lock=False):
    qs = Estimate.objects
    if lock:
        qs = qs.select_for_update()
    obj = qs.filter(pk=estimate_id, patient=patient, branch=branch).first()
    if obj is None:
        raise NotFound('Presupuesto no disponible.')
    return obj


def _totals(lines, discount):
    subtotal = sum(x.quantity * x.unit_price for x in lines)
    if subtotal > MAX_TOTAL:
        raise ValidationError({'lines': 'El subtotal excede el máximo operativo.'})
    if discount > subtotal:
        raise ValidationError({'discount_amount': 'El descuento no puede superar el subtotal.'})
    return subtotal, subtotal - discount


def _money_snapshot(obj):
    return {
        'subtotal': obj.subtotal, 'discount_amount': obj.discount_amount, 'total': obj.total,
        'items': [{'treatment_item': str(x.treatment_item_id), 'description': x.description,
                   'quantity': x.quantity, 'unit_price': x.unit_price}
                  for x in obj.lines.all()],
    }


def _serialize(obj):
    return {
        'id': str(obj.pk), 'number': obj.number, 'branch_id': str(obj.branch_id),
        'patient_id': str(obj.patient_id), 'plan_id': str(obj.plan_id),
        'plan_version': obj.plan_version, 'plan_title': obj.plan.title,
        'status': obj.status, 'version': obj.version, 'currency': obj.currency,
        'valid_until': obj.valid_until.isoformat(), 'notes': obj.notes,
        'subtotal': obj.subtotal, 'discount_amount': obj.discount_amount, 'total': obj.total,
        'created_by': obj.created_by.username, 'created_at': obj.created_at.isoformat(),
        'updated_at': obj.updated_at.isoformat(),
        'issued_at': obj.issued_at.isoformat() if obj.issued_at else None,
        'decided_at': obj.decided_at.isoformat() if obj.decided_at else None,
        'lines': [{
            'id': str(row.pk), 'treatment_item': str(row.treatment_item_id),
            'description': row.description, 'tooth_code': row.tooth_code,
            'quantity': row.quantity, 'unit_price': row.unit_price,
            'line_total': row.quantity * row.unit_price,
        } for row in obj.lines.all()],
        'events': [{
            'id': str(ev.pk), 'action': ev.action, 'author': ev.author.username,
            'reason': ev.reason, 'from_status': ev.from_status, 'to_status': ev.to_status,
            'snapshot': ev.snapshot, 'created_at': ev.created_at.isoformat(),
        } for ev in obj.events.all()],
    }


def _event(obj, action, user, reason, before='', after='', extra=None):
    snap = _money_snapshot(obj)
    if extra:
        snap.update(extra)
    EstimateEvent.objects.create(estimate=obj, author=user, action=action, reason=reason,
                                 from_status=before, to_status=after, snapshot=snap)


def _conflict(obj, value):
    expected = _int(value, 'expected_version', 0, 1000000000)
    if obj.version != expected:
        return Response({'detail': 'Presupuesto actualizado en otra ventana. Vuelva a cargar.'}, status=409)
    return None


class EstimateBase(APIView):
    permission_classes = [IsAuthenticated]

    def finalize_response(self, request, response, *args, **kwargs):
        response = super().finalize_response(request, response, *args, **kwargs)
        response['Cache-Control'] = 'private, no-store'
        response['Pragma'] = 'no-cache'
        return response


class EstimateCollectionView(EstimateBase):
    def get(self, request, patient_id):
        branch, patient = _context(request, patient_id)
        qs = (Estimate.objects.filter(patient=patient, branch=branch)
              .select_related('plan', 'created_by')
              .prefetch_related('lines', 'events__author'))
        return Response({'patient_id': str(patient.pk), 'branch_id': str(branch.pk),
                         'estimates': [_serialize(obj) for obj in qs]})

    def post(self, request, patient_id):
        branch, patient = _context(request, patient_id)
        _keys(request.data, {'plan_id'})
        plan_id = _uuid(request.data.get('plan_id'), 'plan_id')
        # La membresía clínica ya fue validada. Los planes ajenos nunca se ofrecen.
        with transaction.atomic():
            plan = TreatmentPlan.objects.filter(pk=plan_id, patient=patient, branch=branch,
                                                 status__in=['DRAFT', 'ACTIVE']).first()
            if plan is None:
                raise ValidationError({'plan_id': 'El plan debe estar disponible y vigente.'})
            items = list(TreatmentItem.objects.filter(plan=plan, status__in=['PENDING', 'IN_PROGRESS'])
                         .order_by('created_at', 'id'))
            if not items:
                raise ValidationError({'plan_id': 'El plan no tiene procedimientos pendientes por presupuestar.'})
            # Bloqueamos la sucursal para asignar números sin colisiones concurrentes.
            from apps.organizations.models import Branch
            Branch.objects.select_for_update().get(pk=branch.pk)
            counter, _ = EstimateSequence.objects.get_or_create(branch=branch, defaults={'last_number': 0})
            counter.last_number += 1
            counter.save(update_fields=['last_number'])
            obj = Estimate.objects.create(
                branch=branch, patient=patient, plan=plan, plan_version=plan.version,
                sequence=counter.last_number, number=f'COT-{counter.last_number:06d}',
                created_by=request.user, valid_until=timezone.localdate() + timedelta(days=30),
            )
            for n, item in enumerate(items):
                EstimateLine.objects.create(estimate=obj, treatment_item=item,
                                            description=item.description, tooth_code=item.tooth_code,
                                            position=n)
            _event(obj, 'CREATED', request.user, 'Borrador creado desde el plan de tratamiento.', after='DRAFT')
            return Response(_serialize(obj), status=201)


class EstimateDetailView(EstimateBase):
    def get(self, request, patient_id, estimate_id):
        branch, patient = _context(request, patient_id)
        obj = _get(estimate_id, patient, branch)
        return Response(_serialize(obj))


class EstimateUpdateView(EstimateBase):
    def post(self, request, patient_id, estimate_id):
        branch, patient = _context(request, patient_id)
        data = request.data
        _keys(data, {'expected_version', 'lines', 'discount_amount', 'valid_until', 'notes'})
        valid_until = _date(data.get('valid_until'))
        notes = _string(data.get('notes', ''), 'notes', 2500)
        discount = _int(data.get('discount_amount'), 'discount_amount', 0, MAX_TOTAL)
        payloads = data.get('lines')
        if not isinstance(payloads, list) or not payloads:
            raise ValidationError({'lines': 'Debe entregar los procedimientos del presupuesto.'})
        updates = {}
        for payload in payloads:
            _keys(payload, {'id', 'quantity', 'unit_price'})
            uid = _uuid(payload.get('id'), 'id')
            if uid in updates:
                raise ValidationError({'lines': 'No repita una línea.'})
            updates[uid] = (_int(payload.get('quantity'), 'quantity', 1, 50),
                            _int(payload.get('unit_price'), 'unit_price', 0, MAX_UNIT))
        with transaction.atomic():
            obj = _get(estimate_id, patient, branch, lock=True)
            conflict = _conflict(obj, data.get('expected_version'))
            if conflict:
                return conflict
            if obj.status != 'DRAFT':
                raise ValidationError({'status': 'Los importes emitidos no se pueden modificar.'})
            lines = list(obj.lines.select_for_update())
            if set(x.pk for x in lines) != set(updates):
                raise ValidationError({'lines': 'Debe conservar exactamente los procedimientos originales.'})
            for line in lines:
                line.quantity, line.unit_price = updates[line.pk]
            subtotal, total = _totals(lines, discount)
            for line in lines:
                line.save(update_fields=['quantity', 'unit_price'])
            obj.notes = notes
            obj.valid_until = valid_until
            obj.discount_amount = discount
            obj.subtotal, obj.total = subtotal, total
            obj.version += 1
            obj.save(update_fields=['notes', 'valid_until', 'discount_amount',
                                    'subtotal', 'total', 'version', 'updated_at'])
            _event(obj, 'UPDATED', request.user, 'Montos y condiciones del borrador actualizados.',
                   before='DRAFT', after='DRAFT')
            return Response(_serialize(obj))


class EstimateStatusView(EstimateBase):
    def post(self, request, patient_id, estimate_id):
        branch, patient = _context(request, patient_id)
        data = request.data
        _keys(data, {'expected_version', 'status', 'reason', 'decision_method', 'decision_reference'})
        status = data.get('status')
        if not isinstance(status, str) or status not in {'ISSUED', 'ACCEPTED', 'REJECTED', 'VOIDED'}:
            raise ValidationError({'status': 'Acción no permitida.'})
        reason = _string(data.get('reason', ''), 'reason', 1500,
                         minlen=8 if status in {'ACCEPTED', 'REJECTED', 'VOIDED'} else 0)
        method = data.get('decision_method', '')
        reference = data.get('decision_reference', '')
        if status == 'ACCEPTED':
            if not isinstance(method, str) or method not in {'IN_PERSON', 'PHONE', 'EMAIL', 'OTHER'}:
                raise ValidationError({'decision_method': 'Indique cómo se informó la aceptación.'})
            reference = _string(reference, 'decision_reference', 200, minlen=5)
        elif method or reference:
            raise ValidationError({'decision_method': 'Solo registre evidencia de aceptación al aceptar.'})
        with transaction.atomic():
            obj = _get(estimate_id, patient, branch, lock=True)
            conflict = _conflict(obj, data.get('expected_version'))
            if conflict:
                return conflict
            allowed = {
                'DRAFT': {'ISSUED', 'VOIDED'},
                'ISSUED': {'ACCEPTED', 'REJECTED', 'VOIDED'},
            }
            if status not in allowed.get(obj.status, set()):
                raise ValidationError({'status': 'Transición no válida.'})
            if status in {'ISSUED', 'ACCEPTED'} and obj.valid_until < timezone.localdate():
                raise ValidationError({'valid_until': 'El presupuesto está vencido.'})
            if status == 'ISSUED':
                obj.plan.refresh_from_db(fields=['version', 'status'])
                if obj.plan_version != obj.plan.version or obj.plan.status not in {'DRAFT', 'ACTIVE'}:
                    return Response({'detail': 'El plan cambió desde que se creó el presupuesto. Genere uno nuevo.'}, status=409)
                lines = list(obj.lines.all())
                if not lines or any(x.unit_price <= 0 for x in lines):
                    raise ValidationError({'lines': 'Complete el precio de todos los procedimientos antes de emitir.'})
                subtotal, total = _totals(lines, obj.discount_amount)
                if subtotal != obj.subtotal or total != obj.total:
                    raise ValidationError({'total': 'Los montos no coinciden. Guarde nuevamente.'})
                obj.issued_at = timezone.now()
            if status in {'ACCEPTED', 'REJECTED'}:
                obj.decided_at = timezone.now()
            old = obj.status
            obj.status = status
            obj.version += 1
            obj.save(update_fields=['status', 'issued_at', 'decided_at', 'version', 'updated_at'])
            extras = ({'decision_method': method, 'decision_reference': reference,
                       'notice': 'Registro interno de conformidad; no constituye firma digital.'}
                      if status == 'ACCEPTED' else None)
            _event(obj, status, request.user, reason or 'Presupuesto emitido con los valores registrados.',
                   before=old, after=status, extra=extras)
            return Response(_serialize(obj))

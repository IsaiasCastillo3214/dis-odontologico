"""Diagnósticos y planes odontológicos. API privada y con eventos auditables.

No hay PATCH ni DELETE de datos clínicos. Se rechazan estados inválidos, versiones
obsoletas, cruces de sucursal/paciente y procedimientos sin atención autorizada.
"""
from uuid import UUID

from django.db import transaction
from django.utils import timezone
from rest_framework.exceptions import NotFound, ValidationError
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.clinical.permissions import get_authorized_patient, resolve_branch, eligible_appointments
from apps.odontogram.domain import ALL_FDI_SET
from apps.odontogram.models import DentalChartEvent
from apps.patients.models import Patient
from .models import Diagnosis, DiagnosisEvent, TreatmentPlan, TreatmentItem, TreatmentEvent


def _fields(data, allowed):
    if not isinstance(data, dict):
        raise ValidationError({'detail': 'Envíe un objeto JSON.'})
    unknown = set(data) - allowed
    if unknown:
        raise ValidationError({'fields': 'Campos no admitidos: ' + ', '.join(sorted(unknown))})


def _str(data, key, *, minimum=0, maximum=200, required=True):
    raw = data.get(key)
    if raw is None and not required:
        return ''
    if not isinstance(raw, str):
        raise ValidationError({key: 'Debe ingresar texto.'})
    value = raw.strip()
    if not minimum <= len(value) <= maximum:
        raise ValidationError({key: f'Debe contener entre {minimum} y {maximum} caracteres.'})
    return value


def _uuid(data, key, *, optional=False):
    raw = data.get(key)
    if optional and (raw is None or raw == ''):
        return None
    try:
        return UUID(str(raw))
    except (TypeError, ValueError, AttributeError) as exc:
        raise ValidationError({key: 'Identificador inválido.'}) from exc


def _version(data):
    version = data.get('expected_version')
    if type(version) is not int or version < 0:
        raise ValidationError({'expected_version': 'Indique la versión numérica actual del plan.'})
    return version


def _status(data, valid):
    value = data.get('status')
    if not isinstance(value, str) or value not in valid:
        raise ValidationError({'status': 'Transición de estado no permitida.'})
    return value


def _tooth(value, patient, key='tooth_code'):
    if value in (None, ''):
        return ''
    if not isinstance(value, str) or len(value) > 12:
        raise ValidationError({key: 'Seleccione una pieza válida.'})
    if value in ALL_FDI_SET:
        return value
    if value.startswith('SN-') and DentalChartEvent.objects.filter(
        chart__patient=patient, tooth_code=value, action='ADD_SUPERNUMERARY'
    ).exists():
        return value
    raise ValidationError({key: 'La pieza no existe en el odontograma del paciente.'})


def _diagnosis(row):
    return {
        'id': str(row.pk), 'label': row.label, 'tooth_code': row.tooth_code,
        'odontogram_event_id': str(row.odontogram_event_id) if row.odontogram_event_id else None,
        'code_system': row.code_system, 'code': row.code, 'note': row.note,
        'status': row.status, 'author': row.author.username,
        'created_at': row.created_at.isoformat(),
        'events': [{'id': str(e.pk), 'action': e.action, 'reason': e.reason,
                    'author': e.author.username, 'created_at': e.created_at.isoformat()}
                   for e in row.events.all()],
    }


def _item(row):
    return {
        'id': str(row.pk), 'diagnosis': str(row.diagnosis_id) if row.diagnosis_id else None,
        'description': row.description, 'tooth_code': row.tooth_code,
        'priority': row.priority, 'estimated_sessions': row.estimated_sessions,
        'status': row.status, 'created_at': row.created_at.isoformat(),
        'completed_at': row.completed_at.isoformat() if row.completed_at else None,
    }


def _plan(row):
    return {
        'id': str(row.pk), 'title': row.title, 'objective': row.objective,
        'status': row.status, 'version': row.version,
        'author': row.author.username, 'created_at': row.created_at.isoformat(),
        'updated_at': row.updated_at.isoformat(),
        'items': [_item(item) for item in row.items.all()],
        'events': [{'id': str(ev.pk), 'action': ev.action,
                    'item': str(ev.item_id) if ev.item_id else None,
                    'author': ev.author.username, 'from_status': ev.from_status,
                    'to_status': ev.to_status, 'reason': ev.reason,
                    'appointment': str(ev.appointment_id) if ev.appointment_id else None,
                    'created_at': ev.created_at.isoformat()}
                   for ev in row.events.all()],
    }


def _snapshot(patient, branch):
    diagnoses = (Diagnosis.objects.filter(patient=patient, branch=branch)
                 .select_related('author').prefetch_related('events__author'))
    plans = (TreatmentPlan.objects.filter(patient=patient, branch=branch)
             .select_related('author').prefetch_related('items', 'events__author'))
    return {
        'patient_id': str(patient.pk), 'branch_id': str(branch.pk),
        'diagnoses': [_diagnosis(d) for d in diagnoses],
        'plans': [_plan(p) for p in plans],
    }


def _context(request, patient_id):
    branch = resolve_branch(request)
    patient = get_authorized_patient(request.user, branch, patient_id)
    return branch, patient


def _plan_for(patient, branch, plan_id):
    row = (TreatmentPlan.objects.select_for_update().filter(
        pk=plan_id, patient=patient, branch=branch).first())
    if row is None:
        raise NotFound('Plan de tratamiento no disponible.')
    return row


def _conflict(row, expected):
    if row.version != expected:
        return Response({'detail': 'El plan cambió desde que abrió la ficha. Actualice antes de guardar.'}, status=409)
    return None


class ClinicalTreatmentBase(APIView):
    permission_classes = [IsAuthenticated]

    def finalize_response(self, request, response, *args, **kwargs):
        response = super().finalize_response(request, response, *args, **kwargs)
        response['Cache-Control'] = 'private, no-store'
        response['Pragma'] = 'no-cache'
        return response


class TreatmentOverviewView(ClinicalTreatmentBase):
    def get(self, request, patient_id):
        branch, patient = _context(request, patient_id)
        return Response(_snapshot(patient, branch))


class DiagnosisCreateView(ClinicalTreatmentBase):
    def post(self, request, patient_id):
        branch, patient = _context(request, patient_id)
        data = request.data
        _fields(data, {'label', 'tooth_code', 'odontogram_event_id', 'note', 'code_system', 'code'})
        label = _str(data, 'label', minimum=3, maximum=200)
        note = _str(data, 'note', maximum=3000, required=False)
        tooth = _tooth(data.get('tooth_code'), patient)
        system = _str(data, 'code_system', maximum=40, required=False)
        code = _str(data, 'code', maximum=40, required=False)
        if bool(system) != bool(code):
            raise ValidationError({'code': 'Ingrese juntos el sistema y el código, o deje ambos vacíos.'})
        event_id = _uuid(data, 'odontogram_event_id', optional=True)
        event = None
        if event_id:
            event = DentalChartEvent.objects.filter(
                pk=event_id, chart__patient=patient, branch=branch, action='ADD_FINDING'
            ).first()
            if event is None:
                raise ValidationError({'odontogram_event_id': 'Hallazgo no disponible en esta ficha.'})
            if DentalChartEvent.objects.filter(chart=event.chart, target_event=event, action='VOID_EVENT').exists():
                raise ValidationError({'odontogram_event_id': 'El hallazgo fue rectificado.'})
            if tooth and tooth != event.tooth_code:
                raise ValidationError({'tooth_code': 'La pieza no coincide con el hallazgo.'})
            tooth = event.tooth_code
        with transaction.atomic():
            row = Diagnosis.objects.create(
                patient=patient, branch=branch, author=request.user, label=label,
                note=note, tooth_code=tooth, odontogram_event=event,
                code_system=system, code=code,
            )
            DiagnosisEvent.objects.create(diagnosis=row, action='CREATED', author=request.user, reason='Diagnóstico registrado.')
        return Response(_snapshot(patient, branch), status=201)


class DiagnosisStatusView(ClinicalTreatmentBase):
    def post(self, request, patient_id, diagnosis_id):
        branch, patient = _context(request, patient_id)
        _fields(request.data, {'status', 'reason'})
        target = _status(request.data, {'RESOLVED', 'ENTERED_IN_ERROR'})
        reason = _str(request.data, 'reason', minimum=8, maximum=2000)
        with transaction.atomic():
            row = Diagnosis.objects.select_for_update().filter(
                pk=diagnosis_id, patient=patient, branch=branch).first()
            if row is None:
                raise NotFound('Diagnóstico no disponible.')
            if row.status != 'ACTIVE':
                raise ValidationError({'status': 'Este diagnóstico ya fue cerrado.'})
            if target == 'ENTERED_IN_ERROR' and TreatmentItem.objects.filter(diagnosis=row).exclude(
                status='CANCELLED'
            ).exists():
                raise ValidationError({'status': 'El diagnóstico está vinculado a un procedimiento. Resuelva la vinculación antes de rectificarlo.'})
            row.status = target
            row.save(update_fields=['status', 'updated_at'])
            DiagnosisEvent.objects.create(diagnosis=row, action=target, author=request.user, reason=reason)
        return Response(_snapshot(patient, branch))


class PlanCreateView(ClinicalTreatmentBase):
    def post(self, request, patient_id):
        branch, patient = _context(request, patient_id)
        _fields(request.data, {'title', 'objective'})
        title = _str(request.data, 'title', minimum=5, maximum=200)
        objective = _str(request.data, 'objective', minimum=8, maximum=4000)
        with transaction.atomic():
            plan = TreatmentPlan.objects.create(patient=patient, branch=branch,
                                                author=request.user, title=title, objective=objective)
            TreatmentEvent.objects.create(plan=plan, action='PLAN_CREATED', author=request.user,
                                          to_status='DRAFT', reason='Plan creado como borrador.')
        return Response(_snapshot(patient, branch), status=201)


class PlanStatusView(ClinicalTreatmentBase):
    def post(self, request, patient_id, plan_id):
        branch, patient = _context(request, patient_id)
        _fields(request.data, {'status', 'reason', 'expected_version'})
        target = _status(request.data, {'ACTIVE', 'COMPLETED', 'CANCELLED'})
        expected = _version(request.data)
        reason = _str(request.data, 'reason', minimum=8 if target == 'CANCELLED' else 0,
                      maximum=2000, required=(target == 'CANCELLED'))
        transitions = {'DRAFT': {'ACTIVE', 'CANCELLED'}, 'ACTIVE': {'COMPLETED', 'CANCELLED'}}
        with transaction.atomic():
            plan = _plan_for(patient, branch, plan_id)
            conflict = _conflict(plan, expected)
            if conflict:
                return conflict
            if target not in transitions.get(plan.status, set()):
                raise ValidationError({'status': 'Transición no permitida para este plan.'})
            items = list(plan.items.all())
            if target == 'ACTIVE' and not items:
                raise ValidationError({'status': 'Agregue al menos un procedimiento antes de activar el plan.'})
            if target == 'COMPLETED' and (not any(x.status == 'COMPLETED' for x in items)
                                           or any(x.status not in {'COMPLETED', 'CANCELLED'} for x in items)):
                raise ValidationError({'status': 'Complete o cancele los procedimientos pendientes. Debe haber al menos uno realizado.'})
            previous = plan.status
            plan.status = target
            plan.version += 1
            plan.save(update_fields=['status', 'version', 'updated_at'])
            TreatmentEvent.objects.create(
                plan=plan, action={'ACTIVE': 'PLAN_ACTIVATED', 'COMPLETED': 'PLAN_COMPLETED',
                                   'CANCELLED': 'PLAN_CANCELLED'}[target], author=request.user,
                from_status=previous, to_status=target,
                reason=reason or f'Plan cambió de {previous} a {target}.',
            )
        return Response(_snapshot(patient, branch))


class PlanItemCreateView(ClinicalTreatmentBase):
    def post(self, request, patient_id, plan_id):
        branch, patient = _context(request, patient_id)
        data = request.data
        _fields(data, {'description', 'tooth_code', 'diagnosis', 'priority', 'estimated_sessions', 'expected_version'})
        expected = _version(data)
        description = _str(data, 'description', minimum=5, maximum=240)
        tooth = _tooth(data.get('tooth_code'), patient)
        priority = data.get('priority', 'ROUTINE')
        if not isinstance(priority, str) or priority not in {'ROUTINE', 'IMPORTANT', 'URGENT'}:
            raise ValidationError({'priority': 'Seleccione una prioridad válida.'})
        sessions = data.get('estimated_sessions', 1)
        if type(sessions) is not int or not 1 <= sessions <= 60:
            raise ValidationError({'estimated_sessions': 'Indique entre 1 y 60 sesiones.'})
        diagnosis_id = _uuid(data, 'diagnosis', optional=True)
        with transaction.atomic():
            plan = _plan_for(patient, branch, plan_id)
            conflict = _conflict(plan, expected)
            if conflict:
                return conflict
            if plan.status not in {'DRAFT', 'ACTIVE'}:
                raise ValidationError({'status': 'No se pueden agregar procedimientos a un plan cerrado.'})
            diagnosis = None
            if diagnosis_id:
                diagnosis = Diagnosis.objects.filter(pk=diagnosis_id, patient=patient, branch=branch).first()
                if not diagnosis or diagnosis.status != 'ACTIVE':
                    raise ValidationError({'diagnosis': 'Seleccione un diagnóstico activo de este paciente y sucursal.'})
                if tooth and diagnosis.tooth_code and tooth != diagnosis.tooth_code:
                    raise ValidationError({'tooth_code': 'La pieza no coincide con el diagnóstico.'})
                tooth = tooth or diagnosis.tooth_code
            item = TreatmentItem.objects.create(plan=plan, diagnosis=diagnosis,
                                                description=description, tooth_code=tooth,
                                                priority=priority, estimated_sessions=sessions)
            plan.version += 1
            plan.save(update_fields=['version', 'updated_at'])
            TreatmentEvent.objects.create(plan=plan, item=item, action='ITEM_ADDED', author=request.user,
                                          to_status='PENDING', reason=description)
        return Response(_snapshot(patient, branch), status=201)


class PlanItemStatusView(ClinicalTreatmentBase):
    def post(self, request, patient_id, plan_id, item_id):
        branch, patient = _context(request, patient_id)
        data = request.data
        _fields(data, {'status', 'reason', 'appointment', 'expected_version'})
        target = _status(data, {'IN_PROGRESS', 'COMPLETED', 'CANCELLED'})
        expected = _version(data)
        reason = _str(data, 'reason', minimum=8 if target in {'COMPLETED', 'CANCELLED'} else 0,
                      maximum=3000, required=(target in {'COMPLETED', 'CANCELLED'}))
        appointment_id = _uuid(data, 'appointment', optional=True)
        if target != 'COMPLETED' and appointment_id:
            raise ValidationError({'appointment': 'La atención solo se vincula al registrar un procedimiento realizado.'})
        transitions = {'PENDING': {'IN_PROGRESS', 'CANCELLED'},
                       'IN_PROGRESS': {'COMPLETED', 'CANCELLED'}}
        with transaction.atomic():
            plan = _plan_for(patient, branch, plan_id)
            conflict = _conflict(plan, expected)
            if conflict:
                return conflict
            if plan.status != 'ACTIVE':
                raise ValidationError({'status': 'El plan debe estar activo.'})
            item = TreatmentItem.objects.select_for_update().filter(pk=item_id, plan=plan).first()
            if item is None:
                raise NotFound('Procedimiento no disponible.')
            if target not in transitions.get(item.status, set()):
                raise ValidationError({'status': 'Transición no permitida para este procedimiento.'})
            appointment = None
            if target == 'COMPLETED':
                if appointment_id is None:
                    raise ValidationError({'appointment': 'Asocie una atención clínica iniciada o finalizada.'})
                appointment = eligible_appointments(request.user, branch, patient).filter(pk=appointment_id).first()
                if appointment is None:
                    raise ValidationError({'appointment': 'La atención no corresponde al paciente, sucursal o profesional.'})
            previous = item.status
            item.status = target
            if target == 'COMPLETED':
                item.completed_at = timezone.now()
                item.save(update_fields=['status', 'completed_at'])
            else:
                item.save(update_fields=['status'])
            plan.version += 1
            plan.save(update_fields=['version', 'updated_at'])
            TreatmentEvent.objects.create(
                plan=plan, item=item,
                action={'IN_PROGRESS': 'ITEM_STARTED', 'COMPLETED': 'ITEM_COMPLETED',
                        'CANCELLED': 'ITEM_CANCELLED'}[target], author=request.user,
                from_status=previous, to_status=target, appointment=appointment,
                reason=reason or f'Procedimiento cambió de {previous} a {target}.',
            )
        return Response(_snapshot(patient, branch))

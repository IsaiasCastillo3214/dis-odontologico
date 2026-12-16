"""Odontograma: endpoint clínico, eventos append-only, revisión por versión.

No retorna datos a roles administrativos. La autorización reutiliza Ficha Clínica.
"""
from uuid import UUID

from django.db import transaction
from rest_framework import status
from rest_framework.exceptions import ValidationError
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.clinical.permissions import get_authorized_patient, resolve_branch
from apps.patients.models import Patient
from .domain import ALL_FDI, ALL_FDI_SET, STATES, FINDINGS, SURFACES, build_snapshot, valid_surface
from .models import DentalChart, DentalChartEvent

ACTIONS = {'SET_STATE', 'ADD_FINDING', 'RESOLVE_FINDING', 'ADD_SUPERNUMERARY', 'VOID_EVENT'}
VALID_KEYS = {
    'SET_STATE': {'action', 'tooth_code', 'state', 'note', 'expected_version'},
    'ADD_FINDING': {'action', 'tooth_code', 'finding', 'surface', 'note', 'expected_version'},
    'RESOLVE_FINDING': {'action', 'tooth_code', 'target_event', 'note', 'expected_version'},
    'ADD_SUPERNUMERARY': {'action', 'reference_tooth', 'note', 'expected_version'},
    'VOID_EVENT': {'action', 'target_event', 'note', 'expected_version'},
}


def _text(data, key, *, limit=1500, minimum=1):
    value = data.get(key)
    if not isinstance(value, str):
        raise ValidationError({key: 'Debe ingresar texto.'})
    value = value.strip()
    if not minimum <= len(value) <= limit:
        raise ValidationError({key: f'Ingrese entre {minimum} y {limit} caracteres.'})
    return value


def _uuid(data, key):
    try:
        return UUID(str(data.get(key)))
    except (ValueError, TypeError, AttributeError) as exc:
        raise ValidationError({key: 'Seleccione un registro válido.'}) from exc


def _serialize_event(event, voided):
    return {
        'id': str(event.pk), 'action': event.action, 'tooth_code': event.tooth_code,
        'reference_tooth': event.reference_tooth,
        'state': event.state, 'finding': event.finding, 'surface': event.surface,
        'target_event': str(event.target_event_id) if event.target_event_id else None,
        'note': event.note, 'author': event.author.username,
        'created_at': event.created_at.isoformat(), 'voided': event.pk in voided,
    }


def _snapshot(chart, patient):
    events = (list(DentalChartEvent.objects.filter(chart=chart).select_related('author').order_by('created_at', 'id'))
              if chart else [])
    voided = {e.target_event_id for e in events if e.action == 'VOID_EVENT'}
    teeth = build_snapshot(events)
    return {
        'patient_id': str(patient.pk),
        'version': chart.version if chart else 0,
        'updated_at': chart.updated_at.isoformat() if chart and chart.version else None,
        'updated_by': chart.updated_by.username if chart and chart.updated_by_id else None,
        'teeth': [teeth[code] for code in ALL_FDI] + [teeth[c] for c in sorted(teeth) if c.startswith('SN-')],
        'events_total': len(events),
        'events': [_serialize_event(e, voided) for e in reversed(events[-150:])],
    }


class DentalChartView(APIView):
    permission_classes = [IsAuthenticated]

    def finalize_response(self, request, response, *args, **kwargs):
        response = super().finalize_response(request, response, *args, **kwargs)
        response['Cache-Control'] = 'private, no-store'
        response['Pragma'] = 'no-cache'
        return response

    def get(self, request, patient_id):
        branch = resolve_branch(request)
        patient = get_authorized_patient(request.user, branch, patient_id)
        chart = DentalChart.objects.filter(patient=patient).select_related('updated_by').first()
        return Response(_snapshot(chart, patient))

    def post(self, request, patient_id):
        branch = resolve_branch(request)
        patient = get_authorized_patient(request.user, branch, patient_id)
        data = request.data
        if not isinstance(data, dict):
            raise ValidationError({'detail': 'Envíe un objeto JSON.'})
        action = data.get('action')
        if not isinstance(action, str) or action not in ACTIONS:
            raise ValidationError({'action': 'Acción no permitida.'})
        unknown = set(data) - VALID_KEYS[action]
        if unknown:
            raise ValidationError({'fields': 'Campos no admitidos: ' + ', '.join(sorted(unknown))})
        version = data.get('expected_version')
        if isinstance(version, bool) or not isinstance(version, int) or version < 0:
            raise ValidationError({'expected_version': 'Debe indicar la versión actual del odontograma.'})
        note = _text(data, 'note', minimum=5)
        with transaction.atomic():
            # Serializar el primer evento también cuando todavía no existe DentalChart.
            Patient.objects.select_for_update().get(pk=patient.pk)
            chart, _ = DentalChart.objects.select_for_update().get_or_create(patient=patient)
            if chart.version != version:
                return Response({'detail': 'Otro profesional modificó el odontograma. Actualice antes de guardar.'}, status=409)
            events = list(chart.events.select_related('author').order_by('created_at', 'id'))
            current = build_snapshot(events)
            voided = {ev.target_event_id for ev in events if ev.action == 'VOID_EVENT'}
            values = {'chart': chart, 'branch': branch, 'author': request.user, 'action': action, 'note': note}

            if action == 'ADD_SUPERNUMERARY':
                reference = data.get('reference_tooth')
                if not isinstance(reference, str) or reference not in ALL_FDI_SET:
                    raise ValidationError({'reference_tooth': 'Seleccione una posición FDI de referencia válida.'})
                chart.extra_counter += 1
                values.update(tooth_code=f'SN-{chart.extra_counter:04d}', reference_tooth=reference, state='PRESENT')

            elif action == 'VOID_EVENT':
                target = chart.events.filter(pk=_uuid(data, 'target_event')).first()
                if not target or target.action in {'VOID_EVENT', 'ADD_SUPERNUMERARY'} or target.pk in voided:
                    raise ValidationError({'target_event': 'Registro no rectificable o ya rectificado.'})
                if target.action == 'SET_STATE' and current[target.tooth_code]['findings']:
                    raise ValidationError({'target_event': 'Resuelva los hallazgos activos antes de rectificar el estado de la pieza.'})
                if target.action == 'RESOLVE_FINDING' and current[target.tooth_code]['state'] not in {'PRESENT', 'IMPLANT', 'IMPACTED'}:
                    raise ValidationError({'target_event': 'No puede reactivar un hallazgo de una pieza que actualmente está ausente o sin evaluar.'})
                if target.action == 'ADD_FINDING' and any(
                    e.action == 'RESOLVE_FINDING' and e.target_event_id == target.pk and e.pk not in voided
                    for e in events
                ):
                    raise ValidationError({'target_event': 'Primero rectifique la resolución vinculada a este hallazgo.'})
                values.update(tooth_code=target.tooth_code, target_event=target)

            else:
                tooth_code = data.get('tooth_code')
                if not isinstance(tooth_code, str) or tooth_code not in current:
                    raise ValidationError({'tooth_code': 'Pieza dental no registrada en el odontograma.'})
                values['tooth_code'] = tooth_code
                if action == 'SET_STATE':
                    state_value = data.get('state')
                    if not isinstance(state_value, str) or state_value not in STATES:
                        raise ValidationError({'state': 'Estado dental no válido.'})
                    if state_value in {'MISSING', 'EXTRACTED', 'AGENESIS', 'UNERUPTED'} and current[tooth_code]['findings']:
                        raise ValidationError({'state': 'Resuelva los hallazgos activos de esta pieza antes de registrar su ausencia o no erupción.'})
                    values['state'] = state_value
                elif action == 'ADD_FINDING':
                    finding = data.get('finding')
                    surface = data.get('surface')
                    if not isinstance(finding, str) or finding not in FINDINGS:
                        raise ValidationError({'finding': 'Tipo de hallazgo no válido.'})
                    if not valid_surface(tooth_code, surface, current[tooth_code]['reference_tooth']):
                        raise ValidationError({'surface': 'Superficie no válida para esta pieza.'})
                    if current[tooth_code]['state'] not in {'PRESENT', 'IMPLANT', 'IMPACTED'}:
                        raise ValidationError({'tooth_code': 'Registre la presencia de la pieza antes de incorporar hallazgos.'})
                    values.update(finding=finding, surface=surface)
                elif action == 'RESOLVE_FINDING':
                    target = chart.events.filter(pk=_uuid(data, 'target_event')).first()
                    if not target or target.action != 'ADD_FINDING' or target.tooth_code != tooth_code:
                        raise ValidationError({'target_event': 'Hallazgo no válido para esta pieza.'})
                    active = {f['id'] for f in current[tooth_code]['findings']}
                    if str(target.pk) not in active:
                        raise ValidationError({'target_event': 'El hallazgo ya está resuelto o fue rectificado.'})
                    values['target_event'] = target

            DentalChartEvent.objects.create(**values)
            chart.version += 1
            chart.updated_by = request.user
            chart.save(update_fields=['version', 'extra_counter', 'updated_by', 'updated_at'])
            return Response(_snapshot(chart, patient), status=status.HTTP_201_CREATED)

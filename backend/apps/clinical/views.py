"""API privada de ficha clínica: append-only para evoluciones y auditoría de antecedentes."""
from uuid import UUID

from django.db import transaction
from rest_framework import status
from rest_framework.exceptions import NotFound, ValidationError
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from .models import ClinicalHistory, ClinicalHistoryRevision, ClinicalNote, ClinicalNoteAmendment
from .permissions import (
    accessible_patients, eligible_appointments, get_authorized_patient,
    has_clinical_membership, resolve_branch,
)

FIELDS = ('allergies', 'medications', 'medical_conditions', 'surgeries', 'dental_history', 'clinical_alerts')
MAX_LENGTH = 4000


def _serialize_history(row):
    return {
        'id': str(row.pk) if row else None,
        **{field: getattr(row, field) if row else '' for field in FIELDS},
        'updated_at': row.updated_at.isoformat() if row else None,
        'updated_by': row.updated_by.username if row else None,
    }


def _serialize_note(row):
    return {
        'id': str(row.pk), 'appointment': str(row.appointment_id),
        'author': row.author.username, 'content': row.content,
        'created_at': row.created_at.isoformat(),
        'amendments': [
            {'id': str(a.pk), 'reason': a.reason, 'correction': a.correction,
             'amended_by': a.amended_by.username, 'created_at': a.created_at.isoformat()}
            for a in row.amendments.all()
        ],
    }


def _context(request, patient_id=None):
    branch = resolve_branch(request)
    if patient_id is not None:
        patient = get_authorized_patient(request.user, branch, patient_id)
        return branch, patient
    if not has_clinical_membership(request.user, branch):
        raise NotFound('Recurso clínico no disponible.')
    return branch, None


def _validated_text(value, field, limit=MAX_LENGTH):
    if not isinstance(value, str):
        raise ValidationError({field: 'Debe ingresar texto.'})
    clean = value.strip()
    if len(clean) > limit:
        raise ValidationError({field: f'Máximo {limit} caracteres.'})
    return clean


class ClinicalBaseView(APIView):
    """Impedir caché del contenido sanitario en navegadores y proxies."""
    permission_classes = [IsAuthenticated]

    def finalize_response(self, request, response, *args, **kwargs):
        response = super().finalize_response(request, response, *args, **kwargs)
        response['Cache-Control'] = 'private, no-store'
        response['Pragma'] = 'no-cache'
        return response


class EligiblePatientsView(ClinicalBaseView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        branch, _ = _context(request)
        queryset = accessible_patients(request.user, branch).order_by('paternal_last_name', 'first_name')[:200]
        return Response([{'id': str(p.pk), 'full_name': p.full_name, 'document_number': p.document_number}
                         for p in queryset])


class ClinicalHistoryView(ClinicalBaseView):
    permission_classes = [IsAuthenticated]

    def get(self, request, patient_id):
        _, patient = _context(request, patient_id)
        return Response(_serialize_history(ClinicalHistory.objects.filter(patient=patient).first()))

    def patch(self, request, patient_id):
        _, patient = _context(request, patient_id)
        unknown = set(request.data.keys()) - {*FIELDS, 'expected_updated_at'}
        if unknown:
            raise ValidationError({'fields': 'Campos no admitidos: ' + ', '.join(sorted(unknown))})
        if 'expected_updated_at' not in request.data:
            raise ValidationError({'expected_updated_at': 'Indique la versión que está editando.'})
        values = {key: _validated_text(request.data[key], key) for key in FIELDS if key in request.data}
        if not values:
            raise ValidationError({'detail': 'No hay campos para actualizar.'})
        with transaction.atomic():
            # Bloquear también el paciente para serializar el primer registro del historial.
            from apps.patients.models import Patient
            Patient.objects.select_for_update().get(pk=patient.pk)
            row = ClinicalHistory.objects.select_for_update().filter(patient=patient).first()
            previous = _serialize_history(row)
            expected = request.data['expected_updated_at']
            if expected != previous['updated_at']:
                return Response({'detail': 'Otro usuario modificó los antecedentes. Actualice la ficha antes de guardar.'}, status=409)
            for field, value in values.items():
                if row:
                    setattr(row, field, value)
            new_values = {f: values.get(f, previous[f]) for f in FIELDS}
            changed = [f for f in FIELDS if previous[f] != new_values[f]]
            if not changed:
                return Response(previous)
            if not row:
                row = ClinicalHistory(patient=patient, updated_by=request.user, **new_values)
            else:
                row.updated_by = request.user
            row.save()
            ClinicalHistoryRevision.objects.create(
                history=row, previous_values={f: previous[f] for f in FIELDS},
                new_values=new_values, changed_fields=changed, changed_by=request.user,
            )
        return Response(_serialize_history(row))


class ClinicalAuditView(ClinicalBaseView):
    permission_classes = [IsAuthenticated]

    def get(self, request, patient_id):
        _, patient = _context(request, patient_id)
        changes = ClinicalHistoryRevision.objects.filter(history__patient=patient).select_related('changed_by')[:100]
        return Response([{
            'id': str(row.pk), 'changed_fields': row.changed_fields,
            'changed_by': row.changed_by.username, 'created_at': row.created_at.isoformat(),
        } for row in changes])


class ClinicalAppointmentsView(ClinicalBaseView):
    permission_classes = [IsAuthenticated]

    def get(self, request, patient_id):
        branch, patient = _context(request, patient_id)
        qs = eligible_appointments(request.user, branch, patient)[:100]
        return Response([{
            'id': str(a.pk), 'status': a.status,
            'start_at': a.start_at.isoformat(),
        } for a in qs])


class ClinicalNotesView(ClinicalBaseView):
    permission_classes = [IsAuthenticated]

    def get(self, request, patient_id):
        branch, patient = _context(request, patient_id)
        notes = (ClinicalNote.objects.filter(patient=patient, branch=branch)
                 .select_related('author', 'appointment')
                 .prefetch_related('amendments__amended_by').order_by('-created_at')[:100])
        return Response([_serialize_note(row) for row in notes])

    def post(self, request, patient_id):
        branch, patient = _context(request, patient_id)
        allowed = {'appointment', 'content'}
        if set(request.data.keys()) - allowed:
            raise ValidationError({'detail': 'Campos no admitidos.'})
        content = _validated_text(request.data.get('content'), 'content', 12000)
        if not content:
            raise ValidationError({'content': 'La evolución no puede estar vacía.'})
        raw_appointment = request.data.get('appointment')
        try:
            appointment_id = UUID(str(raw_appointment))
        except (TypeError, ValueError, AttributeError) as exc:
            raise ValidationError({'appointment': 'Indique una cita válida.'}) from exc
        appointment = eligible_appointments(request.user, branch, patient).filter(pk=appointment_id).first()
        if not appointment:
            raise ValidationError({'appointment': 'La atención debe estar iniciada o finalizada y asignada a este odontólogo.'})
        note = ClinicalNote.objects.create(
            patient=patient, branch=branch, appointment=appointment,
            author=request.user, content=content,
        )
        return Response(_serialize_note(note), status=status.HTTP_201_CREATED)


class ClinicalNoteAmendmentView(ClinicalBaseView):
    permission_classes = [IsAuthenticated]

    def post(self, request, note_id):
        branch, _ = _context(request)
        note = ClinicalNote.objects.filter(pk=note_id, branch=branch).select_related('patient').first()
        if not note:
            raise NotFound('Evolución no disponible.')
        _context(request, note.patient_id)
        if not request.user.is_superuser and note.author_id != request.user.pk:
            raise NotFound('Evolución no disponible para rectificación.')
        if set(request.data.keys()) - {'reason', 'correction'}:
            raise ValidationError({'detail': 'Campos no admitidos.'})
        reason = _validated_text(request.data.get('reason'), 'reason', 500)
        correction = _validated_text(request.data.get('correction'), 'correction', 12000)
        if not reason or not correction:
            raise ValidationError({'detail': 'Ingrese un motivo y el texto de la rectificación.'})
        amend = ClinicalNoteAmendment.objects.create(
            note=note, reason=reason, correction=correction, amended_by=request.user,
        )
        return Response({'id': str(amend.pk), 'created_at': amend.created_at.isoformat()}, status=201)

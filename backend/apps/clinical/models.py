"""Datos clínicos sensibles. No registrar estos textos en logs ni en notas administrativas.

El historial original de evoluciones no se edita: las rectificaciones se anexan.
Las modificaciones de antecedentes generan una revisión auditable.
"""
import uuid

from django.conf import settings
from django.db import models
from django.utils import timezone


class ClinicalHistory(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    patient = models.OneToOneField('patients.Patient', on_delete=models.PROTECT, related_name='clinical_history')
    allergies = models.TextField(blank=True, default='')
    medications = models.TextField(blank=True, default='')
    medical_conditions = models.TextField(blank=True, default='')
    surgeries = models.TextField(blank=True, default='')
    dental_history = models.TextField(blank=True, default='')
    clinical_alerts = models.TextField(blank=True, default='')
    created_at = models.DateTimeField(default=timezone.now, editable=False)
    updated_at = models.DateTimeField(auto_now=True)
    updated_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name='+')

    class Meta:
        verbose_name = 'Antecedentes clínicos'
        verbose_name_plural = 'Antecedentes clínicos'


class ClinicalHistoryRevision(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    history = models.ForeignKey(ClinicalHistory, on_delete=models.PROTECT, related_name='revisions')
    previous_values = models.JSONField(default=dict)
    new_values = models.JSONField(default=dict)
    changed_fields = models.JSONField(default=list)
    changed_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name='+')
    created_at = models.DateTimeField(default=timezone.now, editable=False)

    class Meta:
        ordering = ['-created_at', '-id']
        verbose_name = 'Revisión de antecedentes clínicos'
        verbose_name_plural = 'Revisiones de antecedentes clínicos'


class ClinicalNote(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    patient = models.ForeignKey('patients.Patient', on_delete=models.PROTECT, related_name='clinical_notes')
    branch = models.ForeignKey('organizations.Branch', on_delete=models.PROTECT, related_name='clinical_notes')
    appointment = models.ForeignKey('bookings.Appointment', on_delete=models.PROTECT, related_name='clinical_notes')
    author = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name='+')
    content = models.TextField()
    created_at = models.DateTimeField(default=timezone.now, editable=False)

    class Meta:
        ordering = ['-created_at', '-id']
        indexes = [models.Index(fields=['patient', 'created_at'])]
        verbose_name = 'Evolución clínica odontológica'
        verbose_name_plural = 'Evoluciones clínicas odontológicas'


class ClinicalNoteAmendment(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    note = models.ForeignKey(ClinicalNote, on_delete=models.PROTECT, related_name='amendments')
    reason = models.CharField(max_length=500)
    correction = models.TextField()
    amended_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name='+')
    created_at = models.DateTimeField(default=timezone.now, editable=False)

    class Meta:
        ordering = ['created_at', 'id']
        verbose_name = 'Rectificación de evolución'
        verbose_name_plural = 'Rectificaciones de evoluciones'

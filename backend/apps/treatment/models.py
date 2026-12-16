"""Registro clínico longitudinal de diagnósticos y planes (nunca se borran desde la API).

Las acciones quedan registradas en eventos. Todos los enlaces llevan FK; las validaciones
entre paciente, sucursal, profesional y cita se implementan obligatoriamente en views.
"""
import uuid
from django.conf import settings
from django.db import models
from django.utils import timezone


class Diagnosis(models.Model):
    STATUS = [('ACTIVE', 'Activo'), ('RESOLVED', 'Resuelto'), ('ENTERED_IN_ERROR', 'Registrado por error')]
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    patient = models.ForeignKey('patients.Patient', on_delete=models.PROTECT, related_name='diagnoses')
    branch = models.ForeignKey('organizations.Branch', on_delete=models.PROTECT, related_name='+')
    author = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name='+')
    label = models.CharField(max_length=200)
    tooth_code = models.CharField(max_length=12, blank=True, default='')
    odontogram_event = models.ForeignKey('odontogram.DentalChartEvent', on_delete=models.PROTECT,
                                        related_name='+', blank=True, null=True)
    # Codificación opcional: no se asignan códigos clínicos automáticamente.
    code_system = models.CharField(max_length=40, blank=True, default='')
    code = models.CharField(max_length=40, blank=True, default='')
    note = models.TextField(blank=True, default='')
    status = models.CharField(max_length=24, choices=STATUS, default='ACTIVE')
    created_at = models.DateTimeField(default=timezone.now, editable=False)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-created_at', '-id']
        indexes = [models.Index(fields=['patient', 'branch', 'status'])]


class DiagnosisEvent(models.Model):
    ACTIONS = [('CREATED', 'Registro'), ('RESOLVED', 'Resolución'),
               ('ENTERED_IN_ERROR', 'Rectificación por error')]
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    diagnosis = models.ForeignKey(Diagnosis, on_delete=models.PROTECT, related_name='events')
    action = models.CharField(max_length=24, choices=ACTIONS)
    author = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name='+')
    reason = models.TextField()
    created_at = models.DateTimeField(default=timezone.now, editable=False)

    class Meta:
        ordering = ['created_at', 'id']


class TreatmentPlan(models.Model):
    STATUS = [('DRAFT', 'Borrador'), ('ACTIVE', 'En ejecución'),
              ('COMPLETED', 'Finalizado'), ('CANCELLED', 'Cancelado')]
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    patient = models.ForeignKey('patients.Patient', on_delete=models.PROTECT, related_name='treatment_plans')
    branch = models.ForeignKey('organizations.Branch', on_delete=models.PROTECT, related_name='+')
    author = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name='+')
    title = models.CharField(max_length=200)
    objective = models.TextField()
    status = models.CharField(max_length=16, choices=STATUS, default='DRAFT')
    version = models.PositiveIntegerField(default=0)
    created_at = models.DateTimeField(default=timezone.now, editable=False)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['-created_at', '-id']
        indexes = [models.Index(fields=['patient', 'branch', 'status'])]


class TreatmentItem(models.Model):
    STATUS = [('PENDING', 'Pendiente'), ('IN_PROGRESS', 'En ejecución'),
              ('COMPLETED', 'Realizado'), ('CANCELLED', 'Cancelado')]
    PRIORITY = [('ROUTINE', 'Normal'), ('IMPORTANT', 'Prioritario'), ('URGENT', 'Urgente')]
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    plan = models.ForeignKey(TreatmentPlan, on_delete=models.PROTECT, related_name='items')
    diagnosis = models.ForeignKey(Diagnosis, on_delete=models.PROTECT, blank=True, null=True, related_name='+')
    description = models.CharField(max_length=240)
    tooth_code = models.CharField(max_length=12, blank=True, default='')
    priority = models.CharField(max_length=12, choices=PRIORITY, default='ROUTINE')
    estimated_sessions = models.PositiveSmallIntegerField(default=1)
    status = models.CharField(max_length=16, choices=STATUS, default='PENDING')
    created_at = models.DateTimeField(default=timezone.now, editable=False)
    completed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ['created_at', 'id']


class TreatmentEvent(models.Model):
    ACTIONS = [
        ('PLAN_CREATED', 'Plan creado'), ('PLAN_ACTIVATED', 'Plan activado'),
        ('PLAN_COMPLETED', 'Plan finalizado'), ('PLAN_CANCELLED', 'Plan cancelado'),
        ('ITEM_ADDED', 'Procedimiento añadido'), ('ITEM_STARTED', 'Procedimiento iniciado'),
        ('ITEM_COMPLETED', 'Procedimiento realizado'), ('ITEM_CANCELLED', 'Procedimiento cancelado'),
    ]
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    plan = models.ForeignKey(TreatmentPlan, on_delete=models.PROTECT, related_name='events')
    item = models.ForeignKey(TreatmentItem, on_delete=models.PROTECT, null=True, blank=True, related_name='+')
    action = models.CharField(max_length=24, choices=ACTIONS)
    author = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name='+')
    appointment = models.ForeignKey('bookings.Appointment', on_delete=models.PROTECT, null=True, blank=True, related_name='+')
    from_status = models.CharField(max_length=24, blank=True, default='')
    to_status = models.CharField(max_length=24, blank=True, default='')
    reason = models.TextField()
    created_at = models.DateTimeField(default=timezone.now, editable=False)

    class Meta:
        ordering = ['created_at', 'id']
        indexes = [models.Index(fields=['plan', 'created_at'])]

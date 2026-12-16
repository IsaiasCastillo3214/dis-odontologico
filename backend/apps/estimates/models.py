"""Presupuestos con instantánea de procedimientos y bitácora inmutable.

Importes en CLP enteros; este módulo NO calcula IVA, copagos ni procesa pagos.
Toda modificación se realiza mediante vistas validadas, no por edición directa.
"""
import uuid
from django.conf import settings
from django.db import models
from django.utils import timezone


class EstimateSequence(models.Model):
    branch = models.OneToOneField('organizations.Branch', on_delete=models.PROTECT, primary_key=True,
                                  related_name='+')
    last_number = models.PositiveIntegerField(default=0)


class Estimate(models.Model):
    STATUS = [('DRAFT', 'Borrador'), ('ISSUED', 'Emitido'),
              ('ACCEPTED', 'Aceptado (registro interno)'), ('REJECTED', 'Rechazado'),
              ('VOIDED', 'Anulado')]
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    branch = models.ForeignKey('organizations.Branch', on_delete=models.PROTECT, related_name='+')
    patient = models.ForeignKey('patients.Patient', on_delete=models.PROTECT, related_name='estimates')
    plan = models.ForeignKey('treatment.TreatmentPlan', on_delete=models.PROTECT, related_name='estimates')
    plan_version = models.PositiveIntegerField()
    sequence = models.PositiveIntegerField()
    number = models.CharField(max_length=24)
    status = models.CharField(max_length=12, choices=STATUS, default='DRAFT')
    version = models.PositiveIntegerField(default=0)
    currency = models.CharField(max_length=3, default='CLP', editable=False)
    notes = models.TextField(blank=True, default='')
    valid_until = models.DateField()
    discount_amount = models.PositiveIntegerField(default=0)
    subtotal = models.PositiveBigIntegerField(default=0)
    total = models.PositiveBigIntegerField(default=0)
    created_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name='+')
    created_at = models.DateTimeField(default=timezone.now, editable=False)
    updated_at = models.DateTimeField(auto_now=True)
    issued_at = models.DateTimeField(null=True, blank=True)
    decided_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ['-created_at', '-number']
        constraints = [
            models.UniqueConstraint(fields=['branch', 'sequence'], name='estimate_unique_branch_sequence'),
            models.UniqueConstraint(fields=['branch', 'number'], name='estimate_unique_branch_number'),
        ]
        indexes = [models.Index(fields=['branch', 'patient', 'status'])]


class EstimateLine(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    estimate = models.ForeignKey(Estimate, on_delete=models.PROTECT, related_name='lines')
    treatment_item = models.ForeignKey('treatment.TreatmentItem', on_delete=models.PROTECT, related_name='+')
    # Instantánea: descripción y pieza del plan al crear el presupuesto.
    description = models.CharField(max_length=240)
    tooth_code = models.CharField(max_length=12, blank=True, default='')
    quantity = models.PositiveSmallIntegerField(default=1)
    unit_price = models.PositiveIntegerField(default=0)
    position = models.PositiveSmallIntegerField(default=0)

    class Meta:
        ordering = ['position', 'id']
        constraints = [models.UniqueConstraint(fields=['estimate', 'treatment_item'],
                                               name='estimate_unique_treatment_item')]


class EstimateEvent(models.Model):
    ACTIONS = [('CREATED', 'Creado'), ('UPDATED', 'Valores actualizados'),
               ('ISSUED', 'Emitido'), ('ACCEPTED', 'Aceptación informada'),
               ('REJECTED', 'Rechazado'), ('VOIDED', 'Anulado')]
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    estimate = models.ForeignKey(Estimate, on_delete=models.PROTECT, related_name='events')
    action = models.CharField(max_length=16, choices=ACTIONS)
    author = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name='+')
    reason = models.TextField()
    from_status = models.CharField(max_length=12, blank=True, default='')
    to_status = models.CharField(max_length=12, blank=True, default='')
    # Valor resumido de la operación, nunca credenciales ni datos de pago.
    snapshot = models.JSONField(default=dict)
    created_at = models.DateTimeField(default=timezone.now, editable=False)

    class Meta:
        ordering = ['created_at', 'id']

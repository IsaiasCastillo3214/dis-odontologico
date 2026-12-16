"""Registro interno de pagos y caja. No genera comprobantes tributarios ni integra pasarelas."""
import uuid
from django.conf import settings
from django.db import models
from django.db.models import Q
from django.utils import timezone


class CashSession(models.Model):
    STATUS = [('OPEN', 'Abierta'), ('CLOSED', 'Cerrada')]
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    branch = models.ForeignKey('organizations.Branch', on_delete=models.PROTECT, related_name='cash_sessions')
    status = models.CharField(max_length=8, choices=STATUS, default='OPEN')
    opening_cash_clp = models.PositiveBigIntegerField(default=0)
    expected_cash_clp = models.PositiveBigIntegerField(null=True, blank=True)
    declared_cash_clp = models.PositiveBigIntegerField(null=True, blank=True)
    opening_note = models.CharField(max_length=300, blank=True, default='')
    closing_note = models.CharField(max_length=500, blank=True, default='')
    opened_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name='+')
    opened_at = models.DateTimeField(default=timezone.now, editable=False)
    closed_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.PROTECT, related_name='+')
    closed_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ['-opened_at']
        constraints = [models.UniqueConstraint(fields=['branch'], condition=Q(status='OPEN'), name='cash_one_open_session_per_branch')]


class CashPayment(models.Model):
    METHODS = [('CASH', 'Efectivo'), ('TRANSFER', 'Transferencia'), ('CARD', 'Tarjeta')]
    STATUS = [('ACTIVE', 'Vigente'), ('VOIDED', 'Anulado')]
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    branch = models.ForeignKey('organizations.Branch', on_delete=models.PROTECT, related_name='+')
    session = models.ForeignKey(CashSession, on_delete=models.PROTECT, related_name='payments')
    estimate = models.ForeignKey('estimates.Estimate', on_delete=models.PROTECT, related_name='cash_payments')
    amount_clp = models.PositiveBigIntegerField()
    method = models.CharField(max_length=12, choices=METHODS)
    reference = models.CharField(max_length=100, blank=True, default='')
    note = models.CharField(max_length=500, blank=True, default='')
    client_token = models.UUIDField(unique=True)
    status = models.CharField(max_length=8, choices=STATUS, default='ACTIVE')
    registered_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name='+')
    registered_at = models.DateTimeField(default=timezone.now, editable=False)
    voided_by = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, null=True, blank=True, related_name='+')
    voided_at = models.DateTimeField(null=True, blank=True)
    void_reason = models.CharField(max_length=500, blank=True, default='')

    class Meta:
        ordering = ['-registered_at']
        indexes = [models.Index(fields=['estimate', 'status']), models.Index(fields=['session', 'status'])]

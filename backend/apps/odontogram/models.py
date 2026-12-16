"""Registro odontológico trazable: los eventos son inmutables y las rectificaciones
son nuevas entradas de auditoría. Sin borrado de evidencia clínica por la API.
"""
import uuid

from django.conf import settings
from django.db import models
from django.utils import timezone


class DentalChart(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    patient = models.OneToOneField('patients.Patient', on_delete=models.PROTECT, related_name='dental_chart')
    version = models.PositiveIntegerField(default=0)
    extra_counter = models.PositiveIntegerField(default=0)
    created_at = models.DateTimeField(default=timezone.now, editable=False)
    updated_at = models.DateTimeField(auto_now=True)
    updated_by = models.ForeignKey(settings.AUTH_USER_MODEL, null=True, blank=True,
                                   on_delete=models.PROTECT, related_name='+')

    class Meta:
        verbose_name = 'Odontograma'
        verbose_name_plural = 'Odontogramas'


class DentalChartEvent(models.Model):
    ACTIONS = (
        ('SET_STATE', 'Registrar estado'),
        ('ADD_FINDING', 'Registrar hallazgo'),
        ('RESOLVE_FINDING', 'Resolver hallazgo'),
        ('ADD_SUPERNUMERARY', 'Agregar pieza supernumeraria'),
        ('VOID_EVENT', 'Rectificar registro'),
    )
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    chart = models.ForeignKey(DentalChart, on_delete=models.PROTECT, related_name='events')
    branch = models.ForeignKey('organizations.Branch', on_delete=models.PROTECT, related_name='+')
    author = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name='+')
    action = models.CharField(max_length=24, choices=ACTIONS)
    tooth_code = models.CharField(max_length=12)
    # Para piezas adicionales, reference_tooth mantiene su posición aproximada FDI.
    reference_tooth = models.CharField(max_length=2, blank=True, default='')
    state = models.CharField(max_length=24, blank=True, default='')
    finding = models.CharField(max_length=24, blank=True, default='')
    surface = models.CharField(max_length=8, blank=True, default='')
    target_event = models.ForeignKey('self', on_delete=models.PROTECT, null=True, blank=True, related_name='+')
    note = models.TextField()
    created_at = models.DateTimeField(default=timezone.now, editable=False)

    class Meta:
        ordering = ['created_at', 'id']
        indexes = [models.Index(fields=['chart', 'created_at'])]
        verbose_name = 'Evento de odontograma'
        verbose_name_plural = 'Eventos de odontograma'

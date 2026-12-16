"""Catálogo administrativo por clínica, separado de las notas clínicas.

No recalcula presupuestos emitidos y no almacena datos clínicos del paciente.
"""
import uuid
from django.core.exceptions import ValidationError
from django.db import models
from django.utils import timezone


class CatalogService(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    organization = models.ForeignKey('organizations.Organization', on_delete=models.PROTECT,
                                     related_name='catalog_services')
    code = models.CharField(max_length=32)
    name = models.CharField(max_length=160)
    category = models.CharField(max_length=80, blank=True, default='')
    description = models.CharField(max_length=500, blank=True, default='')
    default_duration_minutes = models.PositiveSmallIntegerField(default=30)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(default=timezone.now, editable=False)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ['name', 'code']
        constraints = [
            models.UniqueConstraint(fields=['organization', 'code'], name='admcatalog_org_service_code'),
        ]

    def clean(self):
        super().clean()
        if not 5 <= self.default_duration_minutes <= 480:
            raise ValidationError({'default_duration_minutes': 'Debe estar entre 5 y 480 minutos.'})

    def __str__(self):
        return f'{self.code} - {self.name}'


class CatalogTariff(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    service = models.ForeignKey(CatalogService, on_delete=models.PROTECT, related_name='tariffs')
    branch = models.ForeignKey('organizations.Branch', on_delete=models.PROTECT,
                               related_name='catalog_tariffs')
    price_clp = models.PositiveIntegerField()
    valid_from = models.DateField()
    valid_until = models.DateField(null=True, blank=True)
    is_active = models.BooleanField(default=True)
    created_at = models.DateTimeField(default=timezone.now, editable=False)

    class Meta:
        ordering = ['-valid_from', 'service__name']
        constraints = [
            models.UniqueConstraint(fields=['service', 'branch', 'valid_from'],
                                    name='admcatalog_service_branch_date'),
        ]
        indexes = [models.Index(fields=['branch', '-valid_from'], name='admcatalog_branch_date')]

    def clean(self):
        super().clean()
        if self.service_id and self.branch_id and self.service.organization_id != self.branch.organization_id:
            raise ValidationError({'branch': 'La sucursal no pertenece a la clínica de la prestación.'})
        if self.valid_from and self.valid_until and self.valid_until < self.valid_from:
            raise ValidationError({'valid_until': 'La fecha final no puede preceder a la inicial.'})

    def __str__(self):
        return f'{self.service.code}: {self.price_clp} CLP'

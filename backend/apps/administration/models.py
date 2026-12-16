"""Bitácora administrativa append-only. No almacena contraseñas ni datos clínicos."""
import uuid
from django.conf import settings
from django.db import models
from django.utils import timezone


class AdministrationEvent(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    organization = models.ForeignKey('organizations.Organization', on_delete=models.PROTECT, related_name='+')
    actor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.PROTECT, related_name='+')
    action = models.CharField(max_length=40)
    target_type = models.CharField(max_length=25)
    target_id = models.CharField(max_length=64)
    summary = models.CharField(max_length=240)
    details = models.JSONField(default=dict)
    created_at = models.DateTimeField(default=timezone.now, editable=False)

    class Meta:
        ordering = ['-created_at']
        indexes = [models.Index(fields=['organization', '-created_at'])]

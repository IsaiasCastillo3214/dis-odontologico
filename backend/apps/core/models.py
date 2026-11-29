import uuid

from django.db import models


class UUIDTimeStampedModel(models.Model):
    """
    Modelo base abstracto para entidades principales del DIS.

    Entrega:
    - UUID como identificador primario.
    - Fecha de creación.
    - Fecha de última modificación.

    Al ser abstracto, Django NO crea una tabla para este modelo.
    """

    id = models.UUIDField(
        primary_key=True,
        default=uuid.uuid4,
        editable=False,
    )

    created_at = models.DateTimeField(
        auto_now_add=True,
    )

    updated_at = models.DateTimeField(
        auto_now=True,
    )

    class Meta:
        abstract = True
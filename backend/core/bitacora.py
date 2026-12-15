import json

from django.core.serializers.json import DjangoJSONEncoder
from django.utils import timezone

from .models import Auditoria


def _json(datos):
    if datos is None:
        return None
    return json.loads(json.dumps(datos, cls=DjangoJSONEncoder))


def registrar(actor, tabla, id_registro, accion, origen, detalle, datos_nuevos=None, datos_anteriores=None):
    """Escribe en `auditoria` quién ejecutó una operación de negocio.

    accion: INSERT/UPDATE (CHECK de la base); detalle: operación de negocio (p. ej. 'RETIRO').
    Los triggers de la base registran además los cambios de custodia y de estado de llavero
    (con origen 'sistema' y sin actor); esta entrada aporta el actor y el contexto.
    """
    return Auditoria.objects.create(
        usuario_actor=actor,
        tabla_afectada=tabla,
        id_registro=str(id_registro) if id_registro is not None else None,
        accion=accion,
        datos_anteriores=_json(datos_anteriores),
        datos_nuevos=_json(datos_nuevos),
        origen=origen,
        detalle=detalle,
        fecha_evento=timezone.now(),
    )

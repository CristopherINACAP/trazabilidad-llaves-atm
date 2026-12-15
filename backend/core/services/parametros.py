"""Parámetros de negocio editables desde el panel por el administrador.

Si el parámetro no está en la base (tabla parametro_sistema, sql/04) se usa el valor de .env,
de modo que el sistema funciona igual aunque la tabla esté vacía.
"""
from django.conf import settings
from django.db import transaction
from django.utils import timezone

from core import bitacora
from core.catalogos import Accion, Origen, Rol
from core.models import ParametroSistema

from .errores import ReglaNegocioError
from .turnos import exigir_rol

RADIO_GEOCERCA = "geocerca_radio_metros"
RADIO_MINIMO, RADIO_MAXIMO = 10, 1000
MAX_RETIROS = "max_retiros_por_turno"
RETIROS_MINIMO, RETIROS_MAXIMO = 1, 50


def _valor(clave, por_defecto, tipo=float):
    fila = ParametroSistema.objects.filter(clave=clave).only("valor").first()
    if fila is not None:
        try:
            return tipo(fila.valor)
        except (TypeError, ValueError):
            pass
    return tipo(por_defecto)


def max_retiros_turno():
    """Máximo de llaveros que un vigilante puede retirar en un mismo turno."""
    return _valor(MAX_RETIROS, settings.MAX_RETIROS_POR_TURNO, int)


def detalle_retiros():
    fila = ParametroSistema.objects.select_related("usuario_actualiza").filter(clave=MAX_RETIROS).first()
    return {"valor": max_retiros_turno(), "fila": fila, "minimo": RETIROS_MINIMO, "maximo": RETIROS_MAXIMO,
            "por_defecto": settings.MAX_RETIROS_POR_TURNO}


@transaction.atomic
def actualizar_max_retiros(actor, valor, origen=Origen.WEB):
    exigir_rol(actor, Rol.ADMINISTRADOR)
    try:
        cantidad = int(valor)
    except (TypeError, ValueError):
        raise ReglaNegocioError("Ingrese un número entero.", "valor_invalido", 400)
    if not RETIROS_MINIMO <= cantidad <= RETIROS_MAXIMO:
        raise ReglaNegocioError(f"El máximo debe estar entre {RETIROS_MINIMO} y {RETIROS_MAXIMO} llaveros.",
                                "valor_invalido", 400)
    anterior = max_retiros_turno()
    ParametroSistema.objects.update_or_create(
        clave=MAX_RETIROS,
        defaults={"valor": str(cantidad), "actualizado_en": timezone.now(), "usuario_actualiza": actor,
                  "descripcion": "Máximo de llaveros que un vigilante puede retirar en un mismo turno."},
    )
    bitacora.registrar(actor, "parametro_sistema", MAX_RETIROS, Accion.UPDATE, origen, "CONFIGURAR_MAX_RETIROS",
                       {"valor": cantidad}, {"valor": anterior})
    return cantidad


def radio_geocerca():
    """Distancia máxima (m) entre vigilantes para confirmar un traspaso."""
    fila = ParametroSistema.objects.filter(clave=RADIO_GEOCERCA).only("valor").first()
    if fila is not None:
        try:
            return float(fila.valor)
        except (TypeError, ValueError):
            pass
    return float(settings.GEOCERCA_RADIO_METROS)


def detalle_radio():
    """Valor vigente y quién/cuándo lo cambió por última vez (para el panel)."""
    fila = ParametroSistema.objects.select_related("usuario_actualiza").filter(clave=RADIO_GEOCERCA).first()
    return {"valor": radio_geocerca(), "fila": fila, "minimo": RADIO_MINIMO, "maximo": RADIO_MAXIMO,
            "por_defecto": float(settings.GEOCERCA_RADIO_METROS)}


@transaction.atomic
def actualizar_radio(actor, valor, origen=Origen.WEB):
    exigir_rol(actor, Rol.ADMINISTRADOR)
    try:
        metros = int(valor)
    except (TypeError, ValueError):
        raise ReglaNegocioError("Ingrese un número entero de metros.", "valor_invalido", 400)
    if not RADIO_MINIMO <= metros <= RADIO_MAXIMO:
        raise ReglaNegocioError(f"El radio debe estar entre {RADIO_MINIMO} y {RADIO_MAXIMO} metros.", "valor_invalido", 400)
    anterior = radio_geocerca()
    ParametroSistema.objects.update_or_create(
        clave=RADIO_GEOCERCA,
        defaults={"valor": str(metros), "actualizado_en": timezone.now(), "usuario_actualiza": actor,
                  "descripcion": "Distancia máxima en metros entre vigilantes para confirmar un traspaso."},
    )
    bitacora.registrar(actor, "parametro_sistema", RADIO_GEOCERCA, Accion.UPDATE, origen, "CONFIGURAR_GEOCERCA",
                       {"valor": metros}, {"valor": anterior})
    return metros


VIGENCIA_ORDEN = "vigencia_orden_traspaso_min"
VIGENCIA_MINIMO, VIGENCIA_MAXIMO = 15, 720


def vigencia_orden_minutos():
    """Minutos que tienen los vigilantes para ejecutar un traspaso programado por el tesorero."""
    return _valor(VIGENCIA_ORDEN, settings.ORDEN_TRASPASO_VIGENCIA_MINUTOS, int)


def detalle_vigencia():
    fila = ParametroSistema.objects.select_related("usuario_actualiza").filter(clave=VIGENCIA_ORDEN).first()
    return {"valor": vigencia_orden_minutos(), "fila": fila, "minimo": VIGENCIA_MINIMO, "maximo": VIGENCIA_MAXIMO}


@transaction.atomic
def actualizar_vigencia_orden(actor, valor, origen=Origen.WEB):
    exigir_rol(actor, Rol.ADMINISTRADOR)
    try:
        minutos = int(valor)
    except (TypeError, ValueError):
        raise ReglaNegocioError("Ingrese un número entero de minutos.", "valor_invalido", 400)
    if not VIGENCIA_MINIMO <= minutos <= VIGENCIA_MAXIMO:
        raise ReglaNegocioError(f"La vigencia debe estar entre {VIGENCIA_MINIMO} y {VIGENCIA_MAXIMO} minutos.",
                                "valor_invalido", 400)
    anterior = vigencia_orden_minutos()
    ParametroSistema.objects.update_or_create(
        clave=VIGENCIA_ORDEN,
        defaults={"valor": str(minutos), "actualizado_en": timezone.now(), "usuario_actualiza": actor,
                  "descripcion": "Minutos para ejecutar un traspaso programado por el tesorero."},
    )
    bitacora.registrar(actor, "parametro_sistema", VIGENCIA_ORDEN, Accion.UPDATE, origen, "CONFIGURAR_VIGENCIA_ORDEN",
                       {"valor": minutos}, {"valor": anterior})
    return minutos

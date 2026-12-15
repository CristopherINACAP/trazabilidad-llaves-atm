"""Órdenes de traspaso: el tesorero programa en el panel qué llaveros pasa qué vigilante a cuál.

Flujo:
1. El tesorero (en jornada) crea la orden: vigilante de origen, vigilante de destino y llaveros
   (que deben estar en custodia del origen y libres). Vence tras un plazo configurable.
2. La app de ambos vigilantes la recibe (consulta periódica) y habilita el traspaso por QR:
   el origen genera el QR con esos llaveros y el destino lo escanea (geocerca y huella GPS como antes).
3. Al confirmarse el traspaso, la orden queda 'completada'. Un rechazo por geocerca no la cierra:
   pueden reintentar mientras siga vigente. El tesorero puede cancelarla.
"""
from datetime import timedelta

from django.db import transaction
from django.db.models import Q
from django.utils import timezone

from core import bitacora
from core.catalogos import Accion, EstadoOrdenTraspaso, EstadoTraspaso, Origen, Rol
from core.models import Custodia, Llavero, OrdenTraspaso, OrdenTraspasoLlavero, Traspaso, TraspasoLlavero, Usuario

from . import parametros
from .errores import NoEncontradoError, ReglaNegocioError
from .turnos import exigir_rol, turno_activo

MAX_LLAVEROS_POR_ORDEN = 20


def _qs():
    return OrdenTraspaso.objects.select_related("tesorero", "vigilante_origen", "vigilante_destino", "traspaso") \
        .prefetch_related("detalle__llavero")


def expirar_vencidas():
    """Marca 'vencida' toda orden pendiente cuyo plazo pasó (y cancela su QR pendiente, si lo hay)."""
    ahora = timezone.now()
    ids = list(OrdenTraspaso.objects.filter(estado=EstadoOrdenTraspaso.PENDIENTE, vence_en__lt=ahora)
               .values_list("pk", flat=True))
    if not ids:
        return []
    OrdenTraspaso.objects.filter(pk__in=ids, estado=EstadoOrdenTraspaso.PENDIENTE).update(
        estado=EstadoOrdenTraspaso.VENCIDA, fecha_cierre=ahora)
    Traspaso.objects.filter(orden_id__in=ids, estado=EstadoTraspaso.PENDIENTE).update(
        estado=EstadoTraspaso.CANCELADO, observacion="Cancelado: la orden del tesorero venció.")
    for pk in ids:
        bitacora.registrar(None, "orden_traspaso", pk, Accion.UPDATE, Origen.SISTEMA, "VENCER_ORDEN_TRASPASO",
                           {"estado": EstadoOrdenTraspaso.VENCIDA})
    return ids


def pendientes():
    expirar_vencidas()
    return _qs().filter(estado=EstadoOrdenTraspaso.PENDIENTE)


def activas_de(vigilante):
    """Órdenes vigentes donde el vigilante entrega o recibe."""
    return pendientes().filter(Q(vigilante_origen=vigilante) | Q(vigilante_destino=vigilante)).order_by("vence_en")


def codigos(orden):
    return [d.llavero.codigo for d in orden.detalle.all()]


def llaveros_disponibles_de(vigilante):
    """Llaveros que el tesorero puede incluir en una orden: en custodia del vigilante, libres y sin otra orden."""
    en_orden = OrdenTraspasoLlavero.objects.filter(orden__estado=EstadoOrdenTraspaso.PENDIENTE).values("llavero_id")
    en_traspaso = TraspasoLlavero.objects.filter(traspaso__estado=EstadoTraspaso.PENDIENTE).values("llavero_id")
    return (Custodia.objects.filter(usuario=vigilante, fecha_fin__isnull=True, devolucion_solicitada_en__isnull=True)
            .exclude(llavero_id__in=en_orden).exclude(llavero_id__in=en_traspaso)
            .select_related("llavero").order_by("llavero__codigo"))


@transaction.atomic
def crear(tesorero, id_origen, id_destino, ids_llaveros, observacion=None, origen=Origen.WEB):
    exigir_rol(tesorero, Rol.TESORERO)
    from .jornadas import jornada_activa
    if jornada_activa(tesorero) is None:
        raise ReglaNegocioError("Inicie su jornada para programar traspasos.", "sin_jornada")
    expirar_vencidas()

    vigilantes = {u.pk: u for u in Usuario.objects.filter(pk__in=[id_origen, id_destino], activo=True)}
    v_origen, v_destino = vigilantes.get(int(id_origen or 0)), vigilantes.get(int(id_destino or 0))
    for v, rol in ((v_origen, "que entrega"), (v_destino, "que recibe")):
        if v is None or v.rol_normalizado != Rol.VIGILANTE:
            raise NoEncontradoError(f"El vigilante {rol} no existe o no está activo.", "vigilante_invalido")
        if turno_activo(v) is None:
            raise ReglaNegocioError(f"{v.nombre} no tiene un turno en curso.", "vigilante_sin_turno")
    if v_origen.pk == v_destino.pk:
        raise ReglaNegocioError("El vigilante que entrega y el que recibe deben ser distintos.", "vigilantes_iguales")

    ids = list(dict.fromkeys(int(i) for i in (ids_llaveros or [])))
    if not ids:
        raise ReglaNegocioError("Seleccione al menos un llavero.", "llaveros_requeridos", 400)
    if len(ids) > MAX_LLAVEROS_POR_ORDEN:
        raise ReglaNegocioError(f"Máximo {MAX_LLAVEROS_POR_ORDEN} llaveros por traspaso.", "demasiados_llaveros", 400)
    # Bloqueo en orden de PK, igual que el resto de las operaciones sobre llaveros.
    llaveros = list(Llavero.objects.select_for_update().filter(pk__in=ids).order_by("pk"))
    if len(llaveros) != len(ids):
        raise NoEncontradoError("Alguno de los llaveros no existe.", "llavero_no_encontrado")
    disponibles = {c.llavero_id for c in llaveros_disponibles_de(v_origen)}
    no_validos = [l.codigo for l in llaveros if l.pk not in disponibles]
    if no_validos:
        raise ReglaNegocioError(
            f"Estos llaveros no están disponibles en la custodia de {v_origen.nombre} (o ya tienen un traspaso "
            f"o una devolución en curso): {', '.join(no_validos)}.", "llavero_no_disponible")

    ahora = timezone.now()
    orden = OrdenTraspaso.objects.create(
        tesorero=tesorero, vigilante_origen=v_origen, vigilante_destino=v_destino, estado=EstadoOrdenTraspaso.PENDIENTE,
        fecha_creacion=ahora, vence_en=ahora + timedelta(minutes=parametros.vigencia_orden_minutos()),
        observacion=(observacion or "").strip()[:300] or None,
    )
    OrdenTraspasoLlavero.objects.bulk_create([OrdenTraspasoLlavero(orden=orden, llavero=l) for l in llaveros])
    bitacora.registrar(tesorero, "orden_traspaso", orden.pk, Accion.INSERT, origen, "CREAR_ORDEN_TRASPASO",
                       {"origen": v_origen.pk, "destino": v_destino.pk, "llaveros": [l.codigo for l in llaveros],
                        "vence_en": orden.vence_en})
    return orden


@transaction.atomic
def cancelar(tesorero, id_orden, motivo=None, origen=Origen.WEB):
    exigir_rol(tesorero, Rol.TESORERO)
    orden = OrdenTraspaso.objects.select_for_update().filter(pk=id_orden).first()
    if orden is None:
        raise NoEncontradoError("La orden de traspaso no existe.", "orden_no_encontrada")
    if orden.estado != EstadoOrdenTraspaso.PENDIENTE:
        raise ReglaNegocioError("Solo se pueden cancelar órdenes pendientes.", "orden_no_pendiente")
    ahora = timezone.now()
    orden.estado, orden.fecha_cierre = EstadoOrdenTraspaso.CANCELADA, ahora
    orden.observacion = ((orden.observacion + " · ") if orden.observacion else "") + \
        f"Cancelada por {tesorero.nombre}" + (f": {motivo.strip()[:200]}" if motivo and motivo.strip() else "")
    orden.save(update_fields=["estado", "fecha_cierre", "observacion"])
    Traspaso.objects.filter(orden=orden, estado=EstadoTraspaso.PENDIENTE).update(
        estado=EstadoTraspaso.CANCELADO, observacion="Cancelado: el tesorero anuló la orden.")
    bitacora.registrar(tesorero, "orden_traspaso", orden.pk, Accion.UPDATE, origen, "CANCELAR_ORDEN_TRASPASO",
                       {"estado": orden.estado, "motivo": motivo})
    return orden


def exigir_orden_para(emisor, receptor, llaveros, id_orden=None):
    """La orden vigente que autoriza este traspaso (la indicada o la única que calce). Bloquea su fila."""
    expirar_vencidas()
    qs = OrdenTraspaso.objects.select_for_update().filter(
        estado=EstadoOrdenTraspaso.PENDIENTE, vigilante_origen=emisor, vigilante_destino=receptor)
    if id_orden:
        qs = qs.filter(pk=id_orden)
    ids = {l.pk for l in llaveros}
    for orden in qs.order_by("fecha_creacion"):
        if ids <= set(orden.detalle.values_list("llavero_id", flat=True)):
            return orden
    raise ReglaNegocioError(
        "Este traspaso no está programado por tesorería. Pida al tesorero que lo programe en el panel "
        "(llaveros, quién entrega y quién recibe).", "traspaso_sin_orden", 403)


def sigue_vigente(id_orden):
    """Bloquea la orden; si su plazo pasó la marca 'vencida'. Devuelve si sigue pendiente y vigente."""
    orden = OrdenTraspaso.objects.select_for_update().filter(pk=id_orden).first()
    if orden is None or orden.estado != EstadoOrdenTraspaso.PENDIENTE:
        return False
    if orden.vence_en < timezone.now():
        orden.estado, orden.fecha_cierre = EstadoOrdenTraspaso.VENCIDA, timezone.now()
        orden.save(update_fields=["estado", "fecha_cierre"])
        bitacora.registrar(None, "orden_traspaso", orden.pk, Accion.UPDATE, Origen.SISTEMA, "VENCER_ORDEN_TRASPASO",
                           {"estado": orden.estado})
        return False
    return True


def completar(orden, traspaso):
    """Cierra la orden cuando su traspaso se confirma."""
    OrdenTraspaso.objects.filter(pk=orden.pk, estado=EstadoOrdenTraspaso.PENDIENTE).update(
        estado=EstadoOrdenTraspaso.COMPLETADA, fecha_cierre=timezone.now(), traspaso=traspaso)
    bitacora.registrar(None, "orden_traspaso", orden.pk, Accion.UPDATE, Origen.SISTEMA, "COMPLETAR_ORDEN_TRASPASO",
                       {"id_traspaso": traspaso.pk})


def historial(limite=50):
    expirar_vencidas()
    return _qs().exclude(estado=EstadoOrdenTraspaso.PENDIENTE)[:limite]

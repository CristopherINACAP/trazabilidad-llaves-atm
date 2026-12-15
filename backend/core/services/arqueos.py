"""Conciliación (arqueo) de un turno por el supervisor/tesorero.

Columnas existentes: turno.estado ('entregado' -> 'arqueado'), turno.fecha_arqueo,
turno.reporte_final, turno_llavero.devuelto_arqueo (llavero verificado físicamente).
Las diferencias abren una `incidencia` (tipo 'perdida' u 'otro', estado 'abierta').
"""
from django.db import transaction
from django.db.models import Exists, OuterRef
from django.utils import timezone

from core import bitacora
from core.catalogos import Accion, EstadoTurno, Incidencia as Inc, Origen, Rol, TipoMovimiento
from core.models import Custodia, Incidencia, Movimiento, Turno, TurnoLlavero

from .consultas import movimientos_base
from .errores import ReglaNegocioError
from .turnos import exigir_rol


def resumen_turno(turno):
    movs = movimientos_base()

    def ordenar(qs):
        return list(qs.order_by("fecha_movimiento"))

    retirados = ordenar(movs.filter(turno=turno, tipo=TipoMovimiento.INICIO_CUSTODIA))
    recibidos = ordenar(movs.filter(turno=turno, tipo=TipoMovimiento.TRASPASO))
    # Entregados: traspasos donde el vigilante del turno entregó un llavero cuya custodia
    # (de este turno) se cerró en el mismo instante de la confirmación.
    entregados = ordenar(movs.filter(tipo=TipoMovimiento.TRASPASO, traspaso__usuario_entrega=turno.vigilante).filter(
        Exists(Custodia.objects.filter(
            turno=turno, usuario=turno.vigilante, llavero=OuterRef("llavero"), fecha_fin=OuterRef("fecha_movimiento")
        ))
    ))
    devueltos = ordenar(movs.filter(turno=turno, tipo=TipoMovimiento.DEVOLUCION))
    extraviados = ordenar(movs.filter(turno=turno, tipo=TipoMovimiento.EXTRAVIO))
    pendientes = list(Custodia.objects.filter(turno=turno, fecha_fin__isnull=True).select_related("llavero"))
    saldo = len(retirados) + len(recibidos) - len(entregados) - len(devueltos) - len(extraviados)
    return {
        "retirados": retirados,
        "recibidos": recibidos,
        "entregados": entregados,
        "devueltos": devueltos,
        "extraviados": extraviados,
        "pendientes": pendientes,
        "saldo": saldo,
        # El saldo calculado debe coincidir con las custodias que siguen abiertas.
        "consistente": saldo == len(pendientes),
        "incidencias": list(Incidencia.objects.filter(turno=turno).order_by("fecha_reporte")),
    }


@transaction.atomic
def registrar(tesorero, id_turno, verificados, observacion, con_diferencias=False, origen=Origen.WEB):
    """`verificados`: ids de movimientos de devolución cuyo llavero está físicamente en tesorería.
    `con_diferencias`: el supervisor informa una diferencia aunque el sistema no detecte ninguna."""
    exigir_rol(tesorero, Rol.TESORERO)
    turno = Turno.objects.select_for_update().filter(pk=id_turno).first()
    if turno is None:
        raise ReglaNegocioError("El turno no existe.", "turno_no_encontrado", 404)
    if turno.estado == EstadoTurno.ARQUEADO:
        raise ReglaNegocioError("El turno ya fue arqueado.", "turno_ya_arqueado")
    if turno.estado != EstadoTurno.ENTREGADO:
        raise ReglaNegocioError("Solo se pueden arquear turnos entregados por el vigilante.", "turno_no_entregado")

    resumen = resumen_turno(turno)
    verificados = {int(v) for v in verificados or []}
    devueltos_ok = [m for m in resumen["devueltos"] if m.pk in verificados]
    no_verificados = [m for m in resumen["devueltos"] if m.pk not in verificados]
    observacion = (observacion or "").strip()

    diferencias = [f"Devuelto en sistema pero no recibido físicamente: {m.llavero.codigo}" for m in no_verificados]
    diferencias += [f"Sigue en custodia sin devolución: {c.llavero.codigo}" for c in resumen["pendientes"]]
    if not resumen["consistente"]:
        diferencias.append(
            f"Saldo de movimientos ({resumen['saldo']}) no coincide con custodias abiertas ({len(resumen['pendientes'])})."
        )
    if con_diferencias and not diferencias:
        diferencias.append("Diferencia informada por el supervisor.")
    if diferencias and not observacion:
        raise ReglaNegocioError("Debe registrar una observación cuando hay diferencias.", "observacion_requerida", 400)

    ahora = timezone.now()
    TurnoLlavero.objects.filter(turno=turno, llavero__in=[m.llavero for m in devueltos_ok]).update(devuelto_arqueo=True)
    turno.estado = EstadoTurno.ARQUEADO
    turno.fecha_arqueo = ahora
    turno.reporte_final = (f"Con diferencias ({len(diferencias)}). {observacion}" if diferencias
                           else (observacion or "Conciliado sin diferencias."))
    if resumen["extraviados"]:
        codigos = ", ".join(m.llavero.codigo for m in resumen["extraviados"])
        turno.reporte_final += f" Llavero(s) extraviado(s) con incidencia abierta: {codigos}."
    turno.save(update_fields=["estado", "fecha_arqueo", "reporte_final"])

    incidencia = None
    if diferencias:
        incidencia = Incidencia.objects.create(
            usuario_reporta=tesorero, turno=turno,
            llavero=no_verificados[0].llavero if len(no_verificados) == 1 and not resumen["pendientes"] else None,
            tipo=Inc.TIPO_PERDIDA if (no_verificados or resumen["pendientes"]) else Inc.TIPO_OTRO,
            descripcion="Diferencias en arqueo:\n" + "\n".join(diferencias) + f"\nObservación: {observacion}",
            prioridad=Inc.PRIORIDAD_ALTA, estado=Inc.ABIERTA, fecha_reporte=ahora,
        )

    bitacora.registrar(tesorero, "turno", turno.pk, Accion.UPDATE, origen, "ARQUEO_TURNO", {
        "estado": turno.estado, "observacion": observacion, "diferencias": diferencias,
        "verificados": sorted(verificados), "id_incidencia": incidencia.pk if incidencia else None,
    }, {"estado": EstadoTurno.ENTREGADO})
    return turno, diferencias, incidencia


@transaction.atomic
def resolver_incidencia(tesorero, id_incidencia, observacion, origen=Origen.WEB):
    exigir_rol(tesorero, Rol.TESORERO)
    incidencia = Incidencia.objects.select_for_update().filter(pk=id_incidencia).first()
    if incidencia is None:
        raise ReglaNegocioError("La incidencia no existe.", "incidencia_no_encontrada", 404)
    if incidencia.estado == Inc.RESUELTA:
        raise ReglaNegocioError("La incidencia ya está resuelta.", "incidencia_resuelta")
    observacion = (observacion or "").strip()
    if not observacion:
        raise ReglaNegocioError("Indique cómo se resolvió la diferencia.", "observacion_requerida", 400)
    incidencia.estado = Inc.RESUELTA
    incidencia.fecha_resolucion = timezone.now()   # CHECK resolucion_incidencia_valida
    incidencia.observacion_resolucion = observacion
    incidencia.save(update_fields=["estado", "fecha_resolucion", "observacion_resolucion"])
    bitacora.registrar(tesorero, "incidencia", incidencia.pk, Accion.UPDATE, origen, "RESOLVER_INCIDENCIA",
                       {"estado": incidencia.estado, "observacion": observacion})
    return incidencia

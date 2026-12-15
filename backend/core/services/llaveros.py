"""Retiro, devolución y catálogo de llaveros.

En Supabase, al insertar una custodia el trigger `trigger_movimiento_inicio_custodia`
registra automáticamente el movimiento `inicio_custodia` (el retiro). Por eso el
retiro aquí NO inserta movimientos: solo la custodia.
"""
from django.db import IntegrityError, transaction
from django.utils import timezone

from core import bitacora
from core.catalogos import (Accion, EstadoLlavero, EstadoTraspaso, Incidencia as IncidenciaCat, Origen,
                            RecepcionDevolucion, ResultadoDevolucion, Rol, TipoMovimiento)
from core.models import Custodia, Incidencia, Llavero, Movimiento, TraspasoLlavero, TurnoLlavero

from .errores import NoEncontradoError, ReglaNegocioError
from .turnos import exigir_rol, exigir_turno_activo


def buscar_por_codigo(codigo):
    codigo = (codigo or "").strip()
    llavero = Llavero.objects.filter(codigo=codigo).first() if codigo else None
    if llavero is None:
        raise NoEncontradoError(f"No existe un llavero con código '{codigo}'.", "llavero_no_encontrado")
    return llavero


def _bloquear_llavero(codigo):
    """Bloquea la fila del llavero (SELECT ... FOR UPDATE) para serializar operaciones concurrentes."""
    llavero = buscar_por_codigo(codigo)
    return Llavero.objects.select_for_update().get(pk=llavero.pk)


def custodia_activa(llavero):
    return Custodia.objects.select_related("usuario", "turno").filter(llavero=llavero, fecha_fin__isnull=True).first()


def tiene_traspaso_pendiente(llavero):
    from .traspasos import expirar_vencidos

    expirar_vencidos(llaveros=[llavero])
    return TraspasoLlavero.objects.filter(llavero=llavero, traspaso__estado=EstadoTraspaso.PENDIENTE).exists()


OBSERVACION_RETIRO = "Retiro"


def tiene_historial(llavero):
    """Verdadero si el llavero ya fue retirado alguna vez (tiene custodias, aunque estén cerradas)."""
    return Custodia.objects.filter(llavero=llavero).exists()


def retiros_del_turno(turno):
    """Llaveros retirados desde tesorería en el turno (los recibidos por traspaso no cuentan)."""
    if turno is None:
        return 0
    return Custodia.objects.filter(turno=turno, usuario_id=turno.vigilante_id, observacion=OBSERVACION_RETIRO).count()


@transaction.atomic
def retirar(vigilante, codigo, origen=Origen.API):
    exigir_rol(vigilante, Rol.VIGILANTE)
    turno = exigir_turno_activo(vigilante, bloquear=True)  # serializa retiros del turno (límite por turno)
    llavero = _bloquear_llavero(codigo)

    if llavero.estado == EstadoLlavero.OBSERVADO:
        raise ReglaNegocioError("El llavero está observado (desactivado) y no puede retirarse.", "llavero_observado")
    actual = custodia_activa(llavero)
    if actual is not None:
        if actual.usuario_id == vigilante.pk:
            raise ReglaNegocioError("Usted ya tiene este llavero en custodia.", "llavero_ya_en_su_custodia")
        raise ReglaNegocioError(f"El llavero está en custodia de {actual.usuario.nombre}.", "llavero_no_disponible")
    if llavero.estado != EstadoLlavero.DISPONIBLE:
        raise ReglaNegocioError("El llavero no está disponible.", "llavero_no_disponible")

    from .parametros import max_retiros_turno
    maximo = max_retiros_turno()
    if retiros_del_turno(turno) >= maximo:
        raise ReglaNegocioError(f"Alcanzó el máximo de {maximo} llaveros retirados en este turno. "
                                "Para retirar otro debe iniciar un nuevo turno.", "maximo_retiros_turno")

    ahora = timezone.now()
    try:
        with transaction.atomic():
            custodia = Custodia.objects.create(
                llavero=llavero, usuario=vigilante, turno=turno, fecha_inicio=ahora, observacion=OBSERVACION_RETIRO
            )
    except IntegrityError:
        # Índice custodia_llavero_activa_unica: otra solicitud ganó la carrera.
        raise ReglaNegocioError("El llavero acaba de ser retirado por otro usuario.", "llavero_no_disponible")

    asignacion, creada = TurnoLlavero.objects.get_or_create(
        turno=turno, llavero=llavero, defaults={"fecha_asignacion": ahora, "devuelto_arqueo": False}
    )
    if not creada and asignacion.devuelto_arqueo:
        TurnoLlavero.objects.filter(pk=asignacion.pk).update(devuelto_arqueo=False)
    Llavero.objects.filter(pk=llavero.pk).update(estado=EstadoLlavero.ASIGNADO)
    llavero.estado = EstadoLlavero.ASIGNADO

    # Movimiento creado por el trigger de la base (misma fecha que la custodia).
    movimiento = Movimiento.objects.filter(
        llavero=llavero, tipo=TipoMovimiento.INICIO_CUSTODIA, fecha_movimiento=custodia.fecha_inicio
    ).first()
    bitacora.registrar(vigilante, "custodia", custodia.pk, Accion.INSERT, origen, "RETIRO",
                       {"id_llavero": llavero.pk, "codigo": llavero.codigo, "id_turno": turno.pk})
    return custodia, movimiento


# --- Devolución con recepción del tesorero ------------------------------------
#
# 1. El vigilante SOLICITA la devolución: la custodia sigue abierta (el llavero
#    sigue a su nombre) y queda "esperando recepción del tesorero".
# 2. Cualquier supervisor/tesorero la RECIBE desde la web:
#    - conforme: se cierra la custodia y el llavero queda Disponible.
#    - dañado:   se cierra la custodia, se abre una incidencia de daño y el
#                llavero queda Observado (no se puede retirar).
#    - no llegó: se anula la solicitud; el llavero sigue con el vigilante.
# 3. El vigilante no puede cerrar su turno con solicitudes pendientes
#    (la custodia sigue abierta, ver turnos.finalizar_turno).

@transaction.atomic
def devolver(vigilante, codigo, resultado=ResultadoDevolucion.CONFORME, observacion=None, origen=Origen.API):
    """Solicita la devolución. No cierra la custodia: queda a la espera del tesorero."""
    exigir_rol(vigilante, Rol.VIGILANTE)
    exigir_turno_activo(vigilante)
    llavero = _bloquear_llavero(codigo)

    resultado = (resultado or ResultadoDevolucion.CONFORME).strip().lower()
    if resultado not in ResultadoDevolucion.TODOS:
        raise ReglaNegocioError(f"Resultado inválido. Valores: {', '.join(ResultadoDevolucion.TODOS)}.", "resultado_invalido", 400)
    observacion = (observacion or "").strip() or None
    if resultado == ResultadoDevolucion.CON_OBSERVACION and not observacion:
        raise ReglaNegocioError("Debe indicar la observación.", "observacion_requerida", 400)

    actual = Custodia.objects.select_for_update().filter(llavero=llavero, fecha_fin__isnull=True).first()
    if actual is None or actual.usuario_id != vigilante.pk:
        raise ReglaNegocioError("Este llavero no está en su custodia.", "llavero_no_en_su_custodia")
    if actual.devolucion_solicitada_en is not None:
        raise ReglaNegocioError("Ya solicitó la devolución de este llavero. Espere la recepción del tesorero.",
                                "devolucion_ya_solicitada")
    if tiene_traspaso_pendiente(llavero):
        raise ReglaNegocioError("El llavero tiene un traspaso pendiente. Cancélelo antes de devolver.", "traspaso_pendiente")

    actual.devolucion_solicitada_en = timezone.now()
    actual.devolucion_resultado = resultado
    actual.devolucion_observacion = observacion
    actual.save(update_fields=["devolucion_solicitada_en", "devolucion_resultado", "devolucion_observacion"])
    bitacora.registrar(vigilante, "custodia", actual.pk, Accion.UPDATE, origen, "SOLICITAR_DEVOLUCION",
                       {"id_llavero": llavero.pk, "codigo": llavero.codigo, "resultado": resultado, "observacion": observacion})
    return actual


@transaction.atomic
def cancelar_devolucion(vigilante, codigo, origen=Origen.API):
    """El vigilante retira su solicitud (por ejemplo, si la registró por error)."""
    exigir_rol(vigilante, Rol.VIGILANTE)
    llavero = _bloquear_llavero(codigo)
    actual = Custodia.objects.select_for_update().filter(llavero=llavero, fecha_fin__isnull=True).first()
    if actual is None or actual.usuario_id != vigilante.pk:
        raise ReglaNegocioError("Este llavero no está en su custodia.", "llavero_no_en_su_custodia")
    if actual.devolucion_solicitada_en is None:
        raise ReglaNegocioError("Este llavero no tiene una devolución pendiente.", "sin_devolucion_pendiente")
    _limpiar_solicitud(actual)
    bitacora.registrar(vigilante, "custodia", actual.pk, Accion.UPDATE, origen, "CANCELAR_DEVOLUCION",
                       {"id_llavero": llavero.pk, "codigo": llavero.codigo})
    return actual


def _limpiar_solicitud(custodia):
    custodia.devolucion_solicitada_en = None
    custodia.devolucion_resultado = None
    custodia.devolucion_observacion = None
    custodia.save(update_fields=["devolucion_solicitada_en", "devolucion_resultado", "devolucion_observacion"])


@transaction.atomic
def recibir_devolucion(tesorero, id_custodia, decision, observacion=None, origen=Origen.WEB):
    """Decisión del tesorero (cualquier supervisor) sobre una devolución solicitada."""
    exigir_rol(tesorero, Rol.TESORERO)
    decision = (decision or "").strip().lower()
    if decision not in RecepcionDevolucion.TODOS:
        raise ReglaNegocioError("Decisión de recepción inválida.", "decision_invalida", 400)
    observacion = (observacion or "").strip() or None
    if decision == RecepcionDevolucion.DANADO and not observacion:
        raise ReglaNegocioError("Describa el daño del llavero.", "observacion_requerida", 400)

    actual = Custodia.objects.select_for_update().select_related("llavero", "usuario", "turno").filter(pk=id_custodia).first()
    if actual is None or actual.fecha_fin is not None or actual.devolucion_solicitada_en is None:
        raise ReglaNegocioError("La devolución ya fue procesada o no existe.", "devolucion_no_pendiente")
    llavero = Llavero.objects.select_for_update().get(pk=actual.llavero_id)
    vigilante = actual.usuario
    datos = {"id_llavero": llavero.pk, "codigo": llavero.codigo, "vigilante": vigilante.nombre_usuario,
             "solicitada_en": actual.devolucion_solicitada_en, "decision": decision, "observacion": observacion}

    if decision == RecepcionDevolucion.NO_LLEGO:
        _limpiar_solicitud(actual)
        bitacora.registrar(tesorero, "custodia", actual.pk, Accion.UPDATE, origen, "RECHAZAR_DEVOLUCION_NO_LLEGO", datos)
        return actual, None, None

    ahora = timezone.now()
    danado = decision == RecepcionDevolucion.DANADO
    resultado = ResultadoDevolucion.CON_OBSERVACION if (danado or actual.devolucion_resultado == ResultadoDevolucion.CON_OBSERVACION) \
        else ResultadoDevolucion.CONFORME
    notas = [n for n in (actual.devolucion_observacion and f"Vigilante: {actual.devolucion_observacion}",
                         danado and f"Tesorería (daño): {observacion}",
                         not danado and observacion and f"Tesorería: {observacion}") if n]
    actual.fecha_fin = ahora
    actual.save(update_fields=["fecha_fin"])
    movimiento = Movimiento.objects.create(
        llavero=llavero, usuario_actor=vigilante, turno=actual.turno, tipo=TipoMovimiento.DEVOLUCION,
        descripcion=f"Devolución de llavero {llavero.codigo} recibida por {tesorero.nombre}" + (". " + " | ".join(notas) if notas else ""),
        fecha_movimiento=ahora, usuario_responsable=tesorero, resultado=resultado,
    )
    incidencia = None
    if danado:
        incidencia = Incidencia.objects.create(
            usuario_reporta=tesorero, llavero=llavero, turno=actual.turno, tipo=IncidenciaCat.TIPO_DANO,
            descripcion=f"Llavero {llavero.codigo} devuelto con daño por {vigilante.nombre}.\nDetalle: {observacion}",
            prioridad=IncidenciaCat.PRIORIDAD_MEDIA, estado=IncidenciaCat.ABIERTA, fecha_reporte=ahora,
        )
        Llavero.objects.filter(pk=llavero.pk).update(estado=EstadoLlavero.OBSERVADO)
    else:
        Llavero.objects.filter(pk=llavero.pk).update(estado=EstadoLlavero.DISPONIBLE)
    bitacora.registrar(tesorero, "movimiento", movimiento.pk, Accion.INSERT, origen,
                       "RECIBIR_DEVOLUCION_DANADA" if danado else "RECIBIR_DEVOLUCION",
                       {**datos, "id_incidencia": incidencia.pk if incidencia else None})
    return actual, movimiento, incidencia


# --- Extravío ------------------------------------------------------------------

@transaction.atomic
def reportar_extravio(vigilante, codigo, descripcion, origen=Origen.API):
    """El vigilante declara que perdió un llavero de su custodia.

    Cierra la custodia (para que pueda cerrar su turno), deja el llavero Observado,
    registra un movimiento 'incidencia' en la cadena de custodia y abre una
    incidencia de pérdida crítica para el seguimiento del supervisor.
    """
    exigir_rol(vigilante, Rol.VIGILANTE)
    exigir_turno_activo(vigilante)
    descripcion = (descripcion or "").strip()
    if len(descripcion) < 10:
        raise ReglaNegocioError("Describa brevemente cómo y dónde se perdió el llavero (mínimo 10 caracteres).",
                                "descripcion_requerida", 400)
    llavero = _bloquear_llavero(codigo)
    actual = Custodia.objects.select_for_update().select_related("turno").filter(llavero=llavero, fecha_fin__isnull=True).first()
    if actual is None or actual.usuario_id != vigilante.pk:
        raise ReglaNegocioError("Este llavero no está en su custodia.", "llavero_no_en_su_custodia")
    if tiene_traspaso_pendiente(llavero):
        raise ReglaNegocioError("El llavero tiene un traspaso pendiente. Cancélelo antes de reportar el extravío.",
                                "traspaso_pendiente")

    ahora = timezone.now()
    tenia_devolucion = actual.devolucion_solicitada_en is not None
    actual.fecha_fin = ahora
    actual.observacion = f"Extraviado: {descripcion}"[:500]
    actual.devolucion_solicitada_en = None
    actual.devolucion_resultado = None
    actual.devolucion_observacion = None
    actual.save(update_fields=["fecha_fin", "observacion", "devolucion_solicitada_en", "devolucion_resultado",
                               "devolucion_observacion"])
    movimiento = Movimiento.objects.create(
        llavero=llavero, usuario_actor=vigilante, turno=actual.turno, tipo=TipoMovimiento.EXTRAVIO,
        descripcion=f"Extravío de llavero {llavero.codigo} reportado por {vigilante.nombre}. {descripcion}",
        fecha_movimiento=ahora, usuario_responsable=None,
    )
    incidencia = Incidencia.objects.create(
        usuario_reporta=vigilante, llavero=llavero, turno=actual.turno, tipo=IncidenciaCat.TIPO_PERDIDA,
        descripcion=f"Extravío reportado por el vigilante {vigilante.nombre} (turno #{actual.turno_id}).\nRelato: {descripcion}",
        prioridad=IncidenciaCat.PRIORIDAD_CRITICA, estado=IncidenciaCat.ABIERTA, fecha_reporte=ahora,
    )
    Llavero.objects.filter(pk=llavero.pk).update(estado=EstadoLlavero.OBSERVADO)
    bitacora.registrar(vigilante, "incidencia", incidencia.pk, Accion.INSERT, origen, "REPORTAR_EXTRAVIO", {
        "id_llavero": llavero.pk, "codigo": llavero.codigo, "id_turno": actual.turno_id, "id_movimiento": movimiento.pk,
        "descripcion": descripcion, "anulo_devolucion_pendiente": tenia_devolucion,
    })
    return incidencia


# --- Catálogo (tesorero, web) ------------------------------------------------

@transaction.atomic
def guardar_llavero(actor, datos, llavero=None, origen=Origen.WEB):
    """Crea o edita datos descriptivos. El estado operativo no se edita aquí."""
    exigir_rol(actor, Rol.TESORERO)
    codigo = (datos.get("codigo") or "").strip()
    if not codigo:
        raise ReglaNegocioError("El código es obligatorio.", "codigo_requerido", 400)
    duplicado = Llavero.objects.filter(codigo=codigo)
    if llavero is not None:
        duplicado = duplicado.exclude(pk=llavero.pk)
    if duplicado.exists():
        raise ReglaNegocioError(f"Ya existe un llavero con código '{codigo}'.", "codigo_duplicado")

    anteriores = None
    if llavero is None:
        llavero = Llavero(estado=EstadoLlavero.DISPONIBLE)
        accion, operacion = Accion.INSERT, "CREAR_LLAVERO"
    else:
        llavero = Llavero.objects.select_for_update().get(pk=llavero.pk)
        anteriores = {"codigo": llavero.codigo, "descripcion": llavero.descripcion, "zona": llavero.zona}
        accion, operacion = Accion.UPDATE, "EDITAR_LLAVERO"
        if codigo != llavero.codigo and tiene_historial(llavero):
            raise ReglaNegocioError(
                f"El código de {llavero.codigo} no se puede cambiar: el llavero ya tiene historial y su etiqueta "
                "impresa dejaría de coincidir. Solo puede editar la descripción y la zona.", "codigo_con_historial")
    llavero.codigo = codigo
    llavero.descripcion = (datos.get("descripcion") or "").strip() or None
    llavero.zona = (datos.get("zona") or "").strip() or None
    llavero.save()
    bitacora.registrar(actor, "llavero", llavero.pk, accion, origen, operacion,
                       {"codigo": llavero.codigo, "descripcion": llavero.descripcion, "zona": llavero.zona}, anteriores)
    return llavero


@transaction.atomic
def cambiar_activo(actor, llavero, activar, origen=Origen.WEB):
    """Activar = 'Disponible'; desactivar = 'Observado' (no se puede retirar)."""
    exigir_rol(actor, Rol.TESORERO)
    llavero = Llavero.objects.select_for_update().get(pk=llavero.pk)
    anterior = llavero.estado
    if activar:
        if anterior != EstadoLlavero.OBSERVADO:
            raise ReglaNegocioError("El llavero ya está activo.", "llavero_ya_activo")
        llavero.estado = EstadoLlavero.DISPONIBLE
    else:
        if custodia_activa(llavero) is not None or anterior == EstadoLlavero.ASIGNADO:
            raise ReglaNegocioError("No se puede desactivar un llavero que está en custodia.", "llavero_en_custodia")
        if anterior == EstadoLlavero.OBSERVADO:
            raise ReglaNegocioError("El llavero ya está observado.", "llavero_ya_observado")
        llavero.estado = EstadoLlavero.OBSERVADO
    llavero.save(update_fields=["estado"])
    bitacora.registrar(actor, "llavero", llavero.pk, Accion.UPDATE, origen,
                       "ACTIVAR_LLAVERO" if activar else "DESACTIVAR_LLAVERO", {"estado": llavero.estado}, {"estado": anterior})
    return llavero


@transaction.atomic
def eliminar_llavero(actor, llavero, origen=Origen.WEB):
    """Elimina un llavero sin historial. Con historial (custodias, movimientos, traspasos...) la base lo impide
    para conservar la trazabilidad: en ese caso se informa que debe desactivarse (estado Observado)."""
    from django.db.models import ProtectedError

    exigir_rol(actor, Rol.TESORERO)
    llavero = Llavero.objects.select_for_update().get(pk=llavero.pk)
    if custodia_activa(llavero) is not None:
        raise ReglaNegocioError("No se puede eliminar un llavero que está en custodia.", "llavero_en_custodia")
    datos = {"codigo": llavero.codigo, "descripcion": llavero.descripcion, "zona": llavero.zona, "estado": llavero.estado}
    pk = llavero.pk
    try:
        with transaction.atomic():
            Llavero.objects.filter(pk=pk).delete()
    except (ProtectedError, IntegrityError):
        raise ReglaNegocioError(
            f"El llavero {datos['codigo']} tiene historial de custodia y no puede eliminarse sin perder la trazabilidad. "
            "Use «Desactivar» para sacarlo de operación.", "llavero_con_historial")
    bitacora.registrar(actor, "llavero", pk, Accion.UPDATE, origen, "ELIMINAR_LLAVERO", {"eliminado": True}, datos)
    return datos["codigo"]

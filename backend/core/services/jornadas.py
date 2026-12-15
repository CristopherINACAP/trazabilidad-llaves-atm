"""Jornada del tesorero.

El tesorero inicia y termina su jornada desde el panel web. Un vigilante solo puede iniciar
su turno con un tesorero en jornada, porque es quien le entrega físicamente los llaveros.
Una jornada abierta por más de JORNADA_MAX_HORAS se considera terminada (por si se olvidó cerrarla).
"""
from datetime import timedelta

from django.conf import settings
from django.db import IntegrityError, transaction
from django.utils import timezone

from core import bitacora
from core.catalogos import Accion, EstadoTurno, Origen, Rol
from core.models import JornadaTesorero, Turno, Usuario

from .errores import ReglaNegocioError
from .turnos import exigir_rol


def _vigentes():
    limite = timezone.now() - timedelta(hours=settings.JORNADA_MAX_HORAS)
    return JornadaTesorero.objects.filter(fecha_fin__isnull=True, fecha_inicio__gte=limite)


def jornada_activa(tesorero):
    if tesorero is None:
        return None
    return _vigentes().filter(usuario=tesorero).first()


def tesoreros_en_jornada():
    """Tesoreros activos con jornada abierta (los que el vigilante puede elegir al iniciar turno)."""
    ids = _vigentes().values_list("usuario_id", flat=True)
    return Usuario.objects.filter(pk__in=ids, rol__iexact=Rol.TESORERO, activo=True).order_by("nombre")


def _cerrar_vencidas(tesorero):
    """Cierra una jornada que quedó abierta más allá del máximo (la fecha de fin es el inicio + máximo)."""
    limite = timezone.now() - timedelta(hours=settings.JORNADA_MAX_HORAS)
    for j in JornadaTesorero.objects.filter(usuario=tesorero, fecha_fin__isnull=True, fecha_inicio__lt=limite):
        j.fecha_fin = j.fecha_inicio + timedelta(hours=settings.JORNADA_MAX_HORAS)
        j.save(update_fields=["fecha_fin"])
        bitacora.registrar(None, "jornada_tesorero", j.pk, Accion.UPDATE, Origen.SISTEMA, "CERRAR_JORNADA_VENCIDA",
                           {"fecha_fin": j.fecha_fin})


@transaction.atomic
def iniciar(tesorero, origen=Origen.WEB):
    exigir_rol(tesorero, Rol.TESORERO)
    _cerrar_vencidas(tesorero)
    if jornada_activa(tesorero):
        raise ReglaNegocioError("Su jornada ya está iniciada.", "jornada_ya_iniciada")
    try:
        with transaction.atomic():
            jornada = JornadaTesorero.objects.create(usuario=tesorero, fecha_inicio=timezone.now())
    except IntegrityError:
        raise ReglaNegocioError("Su jornada ya está iniciada.", "jornada_ya_iniciada")
    bitacora.registrar(tesorero, "jornada_tesorero", jornada.pk, Accion.INSERT, origen, "INICIAR_JORNADA",
                       {"fecha_inicio": jornada.fecha_inicio})
    return jornada


@transaction.atomic
def terminar(tesorero, origen=Origen.WEB):
    """Termina la jornada. Devuelve (jornada, turnos_en_curso_a_su_cargo) para avisar al tesorero."""
    exigir_rol(tesorero, Rol.TESORERO)
    jornada = JornadaTesorero.objects.select_for_update().filter(usuario=tesorero, fecha_fin__isnull=True).first()
    if jornada is None:
        raise ReglaNegocioError("No tiene una jornada iniciada.", "sin_jornada")
    jornada.fecha_fin = timezone.now()
    jornada.save(update_fields=["fecha_fin"])
    a_cargo = Turno.objects.filter(supervisor=tesorero, estado=EstadoTurno.EN_CURSO).count()
    bitacora.registrar(tesorero, "jornada_tesorero", jornada.pk, Accion.UPDATE, origen, "TERMINAR_JORNADA",
                       {"fecha_fin": jornada.fecha_fin, "turnos_en_curso_a_cargo": a_cargo})
    return jornada, a_cargo

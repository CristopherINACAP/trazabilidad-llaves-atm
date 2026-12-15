from django.db import IntegrityError, transaction
from django.utils import timezone

from core import bitacora
from core.catalogos import Accion, EstadoTraspaso, EstadoTurno, Origen, Rol
from core.models import Custodia, Traspaso, Turno, Usuario

from .errores import NoEncontradoError, PermisoError, ReglaNegocioError


def exigir_rol(usuario, *roles):
    if usuario is None or usuario.rol_normalizado not in roles:
        raise PermisoError("No tiene permisos para esta operación.")


def turno_activo(usuario, bloquear=False):
    qs = Turno.objects.filter(vigilante=usuario, estado=EstadoTurno.EN_CURSO)
    if bloquear:
        qs = qs.select_for_update()
    return qs.first()


def exigir_turno_activo(usuario, bloquear=False):
    turno = turno_activo(usuario, bloquear=bloquear)
    if turno is None:
        raise ReglaNegocioError("Debe iniciar un turno antes de operar llaveros.", "sin_turno_activo")
    return turno


def _error_turno_abierto(vigilante):
    abierto = Turno.objects.filter(vigilante=vigilante, estado__in=EstadoTurno.ABIERTOS).first()
    if abierto and abierto.estado == EstadoTurno.ENTREGADO:
        return ReglaNegocioError(
            f"Su turno anterior (#{abierto.pk}) está pendiente de arqueo por el supervisor.", "turno_pendiente_arqueo"
        )
    return ReglaNegocioError("Ya tiene un turno en curso.", "turno_ya_activo")


@transaction.atomic
def iniciar_turno(vigilante, id_supervisor, placa=None, origen=Origen.API):
    exigir_rol(vigilante, Rol.VIGILANTE)
    # Bloquea la fila del vigilante para serializar inicios simultáneos.
    Usuario.objects.select_for_update().get(pk=vigilante.pk)
    # La base solo admite un turno abierto (en_curso o entregado) por vigilante.
    if Turno.objects.filter(vigilante=vigilante, estado__in=EstadoTurno.ABIERTOS).exists():
        raise _error_turno_abierto(vigilante)

    supervisor = Usuario.objects.filter(pk=id_supervisor, activo=True).first()
    if supervisor is None or supervisor.rol_normalizado != Rol.TESORERO:
        raise NoEncontradoError("El supervisor indicado no existe o no está activo.", "supervisor_invalido")
    from .jornadas import jornada_activa  # import local: jornadas usa exigir_rol de este módulo
    if jornada_activa(supervisor) is None:
        raise ReglaNegocioError(f"{supervisor.nombre} no tiene su jornada iniciada. Elija un tesorero en jornada "
                                "(es quien le entrega físicamente los llaveros).", "supervisor_sin_jornada")

    try:
        with transaction.atomic():
            turno = Turno.objects.create(
                vigilante=vigilante,
                supervisor=supervisor,
                placa=(placa or "").strip().upper() or None,
                fecha_inicio=timezone.now(),
                estado=EstadoTurno.EN_CURSO,
            )
    except IntegrityError:
        raise _error_turno_abierto(vigilante)

    bitacora.registrar(vigilante, "turno", turno.pk, Accion.INSERT, origen, "INICIAR_TURNO",
                       {"id_supervisor": supervisor.pk, "placa": turno.placa})
    return turno


@transaction.atomic
def finalizar_turno(vigilante, origen=Origen.API):
    exigir_rol(vigilante, Rol.VIGILANTE)
    turno = exigir_turno_activo(vigilante, bloquear=True)

    abiertas = Custodia.objects.filter(usuario=vigilante, fecha_fin__isnull=True)
    por_recibir = abiertas.filter(devolucion_solicitada_en__isnull=False).count()
    en_custodia = abiertas.count()
    if por_recibir and por_recibir == en_custodia:
        raise ReglaNegocioError(
            f"No puede finalizar el turno: {por_recibir} devolución(es) esperan la recepción del tesorero en tesorería.",
            "devolucion_pendiente_aprobacion",
        )
    if en_custodia:
        raise ReglaNegocioError(
            f"No puede finalizar el turno: mantiene {en_custodia} llavero(s) en custodia. Devuélvalos o traspáselos.",
            "turno_con_custodia",
        )
    from .traspasos import expirar_vencidos

    expirar_vencidos()
    pendientes = Traspaso.objects.filter(estado=EstadoTraspaso.PENDIENTE)
    if pendientes.filter(usuario_entrega=vigilante).exists() or pendientes.filter(usuario_recibe=vigilante).exists():
        raise ReglaNegocioError("No puede finalizar el turno con traspasos pendientes.", "turno_con_traspaso_pendiente")

    turno.fecha_entrega = timezone.now()
    turno.estado = EstadoTurno.ENTREGADO
    turno.save(update_fields=["fecha_entrega", "estado"])
    bitacora.registrar(vigilante, "turno", turno.pk, Accion.UPDATE, origen, "FINALIZAR_TURNO",
                       {"estado": turno.estado}, {"estado": EstadoTurno.EN_CURSO})
    return turno

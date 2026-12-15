"""Traspaso de llaveros entre vigilantes con token QR de uso único y geocerca.

Reparto de responsabilidades (una sola lógica, sin duplicar):
- Django: token QR, expiración, receptor esperado, ubicaciones y geocerca.
- Supabase: atm_interno.confirmar_traspaso(id) cierra/abre custodias con bloqueos,
  asocia el llavero al turno receptor y registra el movimiento traspaso_confirmado.

Token: id_traspaso firmado con SECRET_KEY (TimestampSigner). No se guarda en BD.
Uso único: solo se confirma un traspaso 'pendiente', con la fila bloqueada.
Expiración: fecha_solicitud + TRASPASO_TTL_SEGUNDOS (validado en el servidor);
los vencidos pasan a 'cancelado' con observación "Expirado".
"""
from dataclasses import dataclass
from datetime import timedelta
from decimal import ROUND_HALF_UP, Decimal

from django.conf import settings
from django.core import signing
from django.db import DatabaseError, connection, transaction
from django.utils import timezone

from core import bitacora
from core.catalogos import FUENTE_GPS, Accion, EstadoTraspaso, MetodoLectura, Origen, Rol, TipoUbicacion
from core.geo import distancia_metros
from core.models import Custodia, Llavero, Traspaso, TraspasoLlavero, UbicacionTraspaso, Usuario

from . import ordenes, parametros
from .errores import NoEncontradoError, PermisoError, ReglaNegocioError
from .turnos import exigir_rol, exigir_turno_activo, turno_activo

_SALT = "traspaso-llavero"
MAX_LLAVEROS_POR_TRASPASO = 20
OBSERVACION_EXPIRADO = "Expirado: el QR no se confirmó a tiempo."


@dataclass
class ResultadoConfirmacion:
    traspaso: Traspaso
    aceptado: bool
    distancia: float
    mensaje: str


# --- Utilidades ---------------------------------------------------------------

def ttl():
    return timedelta(seconds=settings.TRASPASO_TTL_SEGUNDOS)


def expira_en(traspaso):
    return traspaso.fecha_solicitud + ttl()


def generar_token(traspaso):
    return signing.TimestampSigner(salt=_SALT).sign(str(traspaso.pk))


def _id_desde_token(token):
    try:
        return int(signing.TimestampSigner(salt=_SALT).unsign((token or "").strip()))
    except (signing.BadSignature, ValueError):
        raise ReglaNegocioError("Código QR inválido.", "qr_invalido", 400)


def _coordenada(valor, minimo, maximo, nombre):
    try:
        numero = Decimal(str(valor))
    except Exception:
        raise ReglaNegocioError(f"{nombre} inválida.", "ubicacion_invalida", 400)
    if not numero.is_finite() or not (minimo <= numero <= maximo):
        raise ReglaNegocioError(f"{nombre} fuera de rango.", "ubicacion_invalida", 400)
    return numero.quantize(Decimal("0.0000001"), rounding=ROUND_HALF_UP)


def validar_ubicacion(latitud, longitud, precision):
    """Exige coordenadas válidas y una precisión GPS suficiente."""
    if latitud is None or longitud is None:
        raise ReglaNegocioError("La ubicación es obligatoria para el traspaso.", "ubicacion_requerida", 400)
    lat = _coordenada(latitud, -90, 90, "Latitud")
    lon = _coordenada(longitud, -180, 180, "Longitud")
    if precision is None:
        raise ReglaNegocioError("Falta la precisión del GPS.", "ubicacion_insuficiente", 400)
    try:
        prec = Decimal(str(precision)).quantize(Decimal("0.01"))
    except Exception:
        raise ReglaNegocioError("Precisión inválida.", "ubicacion_invalida", 400)
    if prec < 0:
        raise ReglaNegocioError("Precisión inválida.", "ubicacion_invalida", 400)
    if prec > Decimal(str(settings.GEOCERCA_PRECISION_MAX_METROS)):
        raise ReglaNegocioError(
            f"Precisión GPS insuficiente ({prec} m). Máximo permitido: {settings.GEOCERCA_PRECISION_MAX_METROS:g} m.",
            "ubicacion_insuficiente", 400,
        )
    return lat, lon, prec


def validar_antiguedad(antiguedad):
    """Segundos entre la lectura GPS y el envío; se rechazan lecturas viejas (posible reenvío de una ubicación guardada)."""
    if antiguedad is None:
        return None
    try:
        segundos = max(0, int(antiguedad))
    except (TypeError, ValueError):
        raise ReglaNegocioError("Antigüedad de la ubicación inválida.", "ubicacion_invalida", 400)
    if segundos > settings.GPS_ANTIGUEDAD_MAX_SEGUNDOS:
        raise ReglaNegocioError(
            f"La lectura GPS tiene {segundos} s de antigüedad (máximo {settings.GPS_ANTIGUEDAD_MAX_SEGUNDOS} s). "
            "Espere unos segundos al aire libre y vuelva a intentarlo.", "ubicacion_antigua", 400)
    return segundos


def validar_metodo_lectura(metodo):
    """Cómo leyó el receptor el código. Sin cámara se permite solo si la configuración lo autoriza (queda con alerta)."""
    if metodo is None:
        return None
    if metodo not in MetodoLectura.TODOS:
        raise ReglaNegocioError("Método de lectura inválido.", "metodo_lectura_invalido", 400)
    if metodo not in MetodoLectura.FISICOS and not settings.TRASPASO_PERMITIR_CODIGO_MANUAL:
        raise ReglaNegocioError("El código del traspaso debe leerse escaneando el QR del otro vigilante "
                                "(cámara o lector del equipo).",
                                "codigo_manual_no_permitido", 403)
    return metodo


def expirar_vencidos(llaveros=None):
    """Marca como 'cancelado' (Expirado) todo traspaso pendiente cuyo plazo venció."""
    qs = Traspaso.objects.filter(estado=EstadoTraspaso.PENDIENTE, fecha_solicitud__lt=timezone.now() - ttl())
    if llaveros is not None:
        qs = qs.filter(detalle__llavero__in=llaveros)
    ids = list(qs.values_list("pk", flat=True).distinct())
    if ids:
        Traspaso.objects.filter(pk__in=ids, estado=EstadoTraspaso.PENDIENTE).update(
            estado=EstadoTraspaso.CANCELADO, observacion=OBSERVACION_EXPIRADO
        )
        for pk in ids:
            bitacora.registrar(None, "traspaso", pk, Accion.UPDATE, Origen.SISTEMA, "EXPIRAR_TRASPASO",
                               {"estado": EstadoTraspaso.CANCELADO})
    return ids


def _confirmar_en_bd(id_traspaso):
    """Delegado a la función existente en Supabase (única implementación del cambio de custodia)."""
    with connection.cursor() as cursor:
        cursor.execute("SELECT atm_interno.confirmar_traspaso(%s)", [id_traspaso])
        return cursor.fetchone()[0]


# --- Operaciones --------------------------------------------------------------

@transaction.atomic
def crear(emisor, codigos, id_receptor, latitud, longitud, precision, origen=Origen.API,
          simulada=False, antiguedad=None, id_orden=None):
    exigir_rol(emisor, Rol.VIGILANTE)
    exigir_turno_activo(emisor)
    lat, lon, prec = validar_ubicacion(latitud, longitud, precision)
    antiguedad = validar_antiguedad(antiguedad)
    if simulada:
        raise ReglaNegocioError("El teléfono informa una ubicación simulada. Desactive cualquier app de ubicación "
                                "falsa para poder entregar llaveros.", "ubicacion_simulada", 400)

    codigos = list(dict.fromkeys(c.strip() for c in (codigos or []) if c and c.strip()))
    if not codigos:
        raise ReglaNegocioError("Debe indicar al menos un llavero.", "llaveros_requeridos", 400)
    if len(codigos) > MAX_LLAVEROS_POR_TRASPASO:
        raise ReglaNegocioError(f"Máximo {MAX_LLAVEROS_POR_TRASPASO} llaveros por traspaso.", "demasiados_llaveros", 400)

    receptor = Usuario.objects.filter(pk=id_receptor, activo=True).first()
    if receptor is None or receptor.rol_normalizado != Rol.VIGILANTE:
        raise NoEncontradoError("El receptor no existe o no es un vigilante activo.", "receptor_invalido")
    if receptor.pk == emisor.pk:
        raise ReglaNegocioError("No puede traspasarse llaveros a sí mismo.", "receptor_invalido", 400)
    if turno_activo(receptor) is None:
        raise ReglaNegocioError(f"{receptor.nombre} no tiene un turno en curso.", "receptor_sin_turno")

    encontrados = {l.codigo: l for l in Llavero.objects.filter(codigo__in=codigos)}
    faltantes = [c for c in codigos if c not in encontrados]
    if faltantes:
        raise NoEncontradoError(f"Llaveros no encontrados: {', '.join(faltantes)}.", "llavero_no_encontrado")
    # Bloqueo en orden de PK (mismo orden que la función de la base) para evitar interbloqueos.
    llaveros = list(Llavero.objects.select_for_update().filter(pk__in=[l.pk for l in encontrados.values()]).order_by("pk"))

    expirar_vencidos(llaveros=llaveros)
    for llavero in llaveros:
        custodia = Custodia.objects.filter(llavero=llavero, fecha_fin__isnull=True).first()
        if custodia is None or custodia.usuario_id != emisor.pk:
            raise ReglaNegocioError(f"El llavero {llavero.codigo} no está en su custodia.", "llavero_no_en_su_custodia")
        if custodia.devolucion_solicitada_en is not None:
            raise ReglaNegocioError(f"El llavero {llavero.codigo} tiene una devolución esperando al tesorero. "
                                    "Cancele la devolución para poder traspasarlo.", "devolucion_pendiente")
        if TraspasoLlavero.objects.filter(llavero=llavero, traspaso__estado=EstadoTraspaso.PENDIENTE).exists():
            raise ReglaNegocioError(f"El llavero {llavero.codigo} ya tiene un traspaso pendiente.", "traspaso_pendiente")

    # Solo se traspasa lo que el tesorero programó (orden vigente: mismos vigilantes y esos llaveros).
    orden = ordenes.exigir_orden_para(emisor, receptor, llaveros, id_orden) if settings.TRASPASO_REQUIERE_ORDEN else None

    ahora = timezone.now()
    traspaso = Traspaso.objects.create(
        orden=orden,
        usuario_entrega=emisor, usuario_recibe=receptor, fecha_solicitud=ahora, estado=EstadoTraspaso.PENDIENTE,
    )
    TraspasoLlavero.objects.bulk_create([TraspasoLlavero(traspaso=traspaso, llavero=l) for l in llaveros])
    UbicacionTraspaso.objects.create(
        traspaso=traspaso, tipo_registro=TipoUbicacion.SOLICITUD, latitud=lat, longitud=lon,
        precision_metros=prec, fecha_registro=ahora, fuente=FUENTE_GPS, antiguedad_gps_seg=antiguedad,
    )
    bitacora.registrar(emisor, "traspaso", traspaso.pk, Accion.INSERT, origen, "SOLICITAR_TRASPASO",
                       {"id_receptor": receptor.pk, "llaveros": [l.codigo for l in llaveros],
                        "latitud": lat, "longitud": lon, "precision": prec, "antiguedad_gps_seg": antiguedad})
    return traspaso, generar_token(traspaso)


def _cargar_pendiente(receptor, token, bloquear):
    pk = _id_desde_token(token)
    qs = Traspaso.objects.select_related("usuario_entrega", "usuario_recibe")
    if bloquear:
        qs = qs.select_for_update(of=("self",))
    traspaso = qs.filter(pk=pk).first()
    if traspaso is None:
        raise NoEncontradoError("El traspaso no existe.", "traspaso_no_encontrado")
    if traspaso.usuario_recibe_id != receptor.pk:
        raise PermisoError("Este código QR está dirigido a otro vigilante.", "qr_otro_receptor")
    if traspaso.estado == EstadoTraspaso.PENDIENTE and timezone.now() > expira_en(traspaso):
        # El cambio de estado lo persiste expirar_vencidos(); aquí solo se rechaza.
        raise ReglaNegocioError("El código QR expiró. Solicite uno nuevo.", "qr_expirado")
    if traspaso.estado != EstadoTraspaso.PENDIENTE:
        if traspaso.estado == EstadoTraspaso.CANCELADO and traspaso.observacion == OBSERVACION_EXPIRADO:
            raise ReglaNegocioError("El código QR expiró. Solicite uno nuevo.", "qr_expirado")
        mensajes = {
            EstadoTraspaso.CONFIRMADO: ("Este código QR ya fue utilizado.", "qr_utilizado"),
            EstadoTraspaso.CANCELADO: ("El traspaso fue cancelado.", "traspaso_cancelado"),
            EstadoTraspaso.RECHAZADO: ("El traspaso fue rechazado.", "traspaso_rechazado"),
        }
        mensaje, codigo = mensajes.get(traspaso.estado, ("El traspaso no está pendiente.", "traspaso_no_pendiente"))
        raise ReglaNegocioError(mensaje, codigo)
    return traspaso


@transaction.atomic
def consultar(receptor, token):
    """Vista previa tras escanear el QR (no modifica nada)."""
    exigir_rol(receptor, Rol.VIGILANTE)
    return _cargar_pendiente(receptor, token, bloquear=False)


@transaction.atomic
def confirmar(receptor, token, latitud, longitud, precision, origen=Origen.API,
              metodo_lectura=None, simulada=False, antiguedad=None):
    exigir_rol(receptor, Rol.VIGILANTE)
    exigir_turno_activo(receptor)
    lat, lon, prec = validar_ubicacion(latitud, longitud, precision)
    antiguedad = validar_antiguedad(antiguedad)
    metodo_lectura = validar_metodo_lectura(metodo_lectura)
    traspaso = _cargar_pendiente(receptor, token, bloquear=True)
    # La orden del tesorero debe seguir vigente; si venció, se cierra junto con este QR (y queda registrado).
    if traspaso.orden_id and not ordenes.sigue_vigente(traspaso.orden_id):
        Traspaso.objects.filter(pk=traspaso.pk).update(
            estado=EstadoTraspaso.CANCELADO, observacion="Cancelado: la orden del tesorero venció.")
        traspaso.refresh_from_db()
        return ResultadoConfirmacion(traspaso, False, 0.0, "El traspaso programado por tesorería venció. "
                                     "Pida al tesorero que lo programe nuevamente.")

    solicitud = UbicacionTraspaso.objects.filter(traspaso=traspaso, tipo_registro=TipoUbicacion.SOLICITUD).first()
    if solicitud is None:
        raise ReglaNegocioError("El traspaso no tiene ubicación del emisor.", "ubicacion_emisor_faltante")

    distancia = distancia_metros(solicitud.latitud, solicitud.longitud, lat, lon)
    radio = parametros.radio_geocerca()
    # La huella de la confirmación se guarda siempre (también si se rechaza), como evidencia inmutable.
    UbicacionTraspaso.objects.create(
        traspaso=traspaso, tipo_registro=TipoUbicacion.CONFIRMACION, latitud=lat, longitud=lon,
        precision_metros=prec, fecha_registro=timezone.now(), fuente=FUENTE_GPS,
        metodo_lectura=metodo_lectura, ubicacion_simulada=bool(simulada), antiguedad_gps_seg=antiguedad,
    )
    distancia_dec = Decimal(str(round(distancia, 2)))

    if simulada:
        observacion = "Rechazado: el teléfono del receptor informó una ubicación simulada."
        Traspaso.objects.filter(pk=traspaso.pk).update(
            estado=EstadoTraspaso.RECHAZADO, observacion=observacion, distancia_metros=distancia_dec
        )
        traspaso.refresh_from_db()
        bitacora.registrar(receptor, "traspaso", traspaso.pk, Accion.UPDATE, origen, "RECHAZAR_TRASPASO_GPS_SIMULADO",
                           {"distancia_metros": distancia, "metodo_lectura": metodo_lectura})
        return ResultadoConfirmacion(traspaso, False, distancia,
                                     "Se detectó una ubicación simulada en su teléfono. El traspaso fue rechazado y "
                                     "quedó registrado para el supervisor.")

    if distancia > radio:
        observacion = f"Fuera de geocerca: {distancia:.1f} m (máximo {radio:g} m)."
        Traspaso.objects.filter(pk=traspaso.pk).update(
            estado=EstadoTraspaso.RECHAZADO, observacion=observacion, distancia_metros=distancia_dec
        )
        traspaso.refresh_from_db()
        bitacora.registrar(receptor, "traspaso", traspaso.pk, Accion.UPDATE, origen, "RECHAZAR_TRASPASO_GEOCERCA",
                           {"distancia_metros": distancia, "radio_metros": radio})
        return ResultadoConfirmacion(traspaso, False, distancia, observacion)

    try:
        with transaction.atomic():
            _confirmar_en_bd(traspaso.pk)
    except DatabaseError as e:
        # La función de la base rechazó el cambio (custodia inconsistente, receptor sin turno, etc.).
        detalle = str(getattr(e, "__cause__", None) or e).splitlines()[0]
        raise ReglaNegocioError(f"No se pudo confirmar el traspaso: {detalle}", "traspaso_rechazado_bd")

    Traspaso.objects.filter(pk=traspaso.pk).update(
        observacion=f"Confirmado a {distancia:.1f} m.", distancia_metros=distancia_dec
    )
    traspaso.refresh_from_db()
    codigos = list(traspaso.detalle.values_list("llavero__codigo", flat=True))
    bitacora.registrar(receptor, "traspaso", traspaso.pk, Accion.UPDATE, origen, "CONFIRMAR_TRASPASO",
                       {"distancia_metros": distancia, "llaveros": codigos, "metodo_lectura": metodo_lectura,
                        "antiguedad_gps_seg": antiguedad})
    if traspaso.orden_id:
        ordenes.completar(traspaso.orden, traspaso)
    return ResultadoConfirmacion(traspaso, True, distancia, "Traspaso confirmado.")


@transaction.atomic
def estado_para_participante(usuario, id_traspaso):
    """Devuelve el traspaso solo a su emisor o receptor; marca expirados antes de responder."""
    exigir_rol(usuario, Rol.VIGILANTE)
    traspaso = Traspaso.objects.select_related("usuario_entrega", "usuario_recibe").filter(pk=id_traspaso).first()
    if traspaso is None:
        raise NoEncontradoError("El traspaso no existe.", "traspaso_no_encontrado")
    if usuario.pk not in (traspaso.usuario_entrega_id, traspaso.usuario_recibe_id):
        raise PermisoError("No participa en este traspaso.")
    if traspaso.estado == EstadoTraspaso.PENDIENTE and timezone.now() > expira_en(traspaso):
        expirar_vencidos(llaveros=list(Llavero.objects.filter(traspasos__traspaso=traspaso)))
        traspaso.refresh_from_db()
    return traspaso


@transaction.atomic
def cancelar(emisor, id_traspaso, origen=Origen.API):
    exigir_rol(emisor, Rol.VIGILANTE)
    traspaso = Traspaso.objects.select_for_update().filter(pk=id_traspaso).first()
    if traspaso is None:
        raise NoEncontradoError("El traspaso no existe.", "traspaso_no_encontrado")
    if traspaso.usuario_entrega_id != emisor.pk:
        raise PermisoError("Solo el emisor puede cancelar el traspaso.")
    if traspaso.estado != EstadoTraspaso.PENDIENTE:
        raise ReglaNegocioError("Solo se pueden cancelar traspasos pendientes.", "traspaso_no_pendiente")
    traspaso.estado = EstadoTraspaso.CANCELADO
    traspaso.observacion = "Cancelado por el emisor."
    traspaso.save(update_fields=["estado", "observacion"])
    bitacora.registrar(emisor, "traspaso", traspaso.pk, Accion.UPDATE, origen, "CANCELAR_TRASPASO",
                       {"estado": traspaso.estado})
    return traspaso

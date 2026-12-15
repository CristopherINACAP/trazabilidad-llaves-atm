"""Endpoints REST para Flutter. Toda regla de negocio vive en core.services."""
from django.conf import settings
from django.utils import timezone
from django.contrib.auth import authenticate
from rest_framework import status
from rest_framework.authtoken.models import Token
from rest_framework.decorators import api_view, permission_classes
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response

from core.catalogos import EstadoLlavero, Origen
from core.identidad import usuario_de
from core.services import consultas, jornadas, llaveros as srv_llaveros, ordenes as srv_ordenes, parametros, traspasos as srv_traspasos, turnos as srv_turnos
from core.services.errores import ReglaNegocioError

from . import serializers as s
from .permissions import EsUsuarioActivo, EsVigilante

VIGILANTE = [IsAuthenticated, EsVigilante]


def _datos(serializer_cls, request):
    ser = serializer_cls(data=request.data)
    ser.is_valid(raise_exception=True)
    return ser.validated_data


# --- Salud --------------------------------------------------------------------

@api_view(["GET"])
@permission_classes([AllowAny])
def salud(request):
    """Comprobación de conectividad para la app (no expone datos)."""
    return Response({"ok": True, "servicio": "trazabilidad-llaves-atm", "nombre": "Sistema de Trazabilidad para Llaves ATM", "hora_servidor": timezone.now()})


# --- Autenticación ------------------------------------------------------------

@api_view(["POST"])
@permission_classes([AllowAny])
def login(request):
    d = _datos(s.LoginIn, request)
    user = authenticate(request, username=d["usuario"].strip().lower(), password=d["password"])
    usuario = usuario_de(user) if user else None
    if usuario is None:
        raise ReglaNegocioError("Usuario o contraseña incorrectos, o usuario inactivo.", "credenciales_invalidas", 401)
    token, _ = Token.objects.get_or_create(user=user)
    return Response({
        "token": token.key,
        "usuario": s.usuario_out(usuario),
        "turno_activo": s.turno_out(srv_turnos.turno_activo(usuario)),
    })


@api_view(["POST"])
@permission_classes([IsAuthenticated])
def logout(request):
    Token.objects.filter(user=request.user).delete()
    return Response(status=status.HTTP_204_NO_CONTENT)


@api_view(["GET"])
@permission_classes([IsAuthenticated, EsUsuarioActivo])
def me(request):
    return Response({
        "usuario": s.usuario_out(request.usuario),
        "turno_activo": s.turno_out(srv_turnos.turno_activo(request.usuario)),
        "configuracion": {
            "geocerca_radio_metros": parametros.radio_geocerca(),
            "precision_max_metros": settings.GEOCERCA_PRECISION_MAX_METROS,
            "traspaso_ttl_segundos": settings.TRASPASO_TTL_SEGUNDOS,
            "permitir_codigo_manual": settings.TRASPASO_PERMITIR_CODIGO_MANUAL,
            "max_retiros_turno": parametros.max_retiros_turno(),
            "traspaso_requiere_orden": settings.TRASPASO_REQUIERE_ORDEN,
        },
    })


# --- Turnos -------------------------------------------------------------------

@api_view(["GET"])
@permission_classes(VIGILANTE)
def turno_actual(request):
    return Response({"turno_activo": s.turno_out(srv_turnos.turno_activo(request.usuario))})


@api_view(["POST"])
@permission_classes(VIGILANTE)
def turno_iniciar(request):
    d = _datos(s.IniciarTurnoIn, request)
    turno = srv_turnos.iniciar_turno(request.usuario, d["id_supervisor"], d.get("placa"), Origen.API)
    return Response({"turno_activo": s.turno_out(turno)}, status=status.HTTP_201_CREATED)


@api_view(["POST"])
@permission_classes(VIGILANTE)
def turno_finalizar(request):
    turno = srv_turnos.finalizar_turno(request.usuario, Origen.API)
    return Response({"turno": s.turno_out(turno)})


@api_view(["GET"])
@permission_classes(VIGILANTE)
def supervisores(request):
    # Solo tesoreros con su jornada iniciada: son quienes entregan físicamente los llaveros.
    return Response([s.usuario_out(u) for u in jornadas.tesoreros_en_jornada()])


@api_view(["GET"])
@permission_classes(VIGILANTE)
def vigilantes_en_turno(request):
    return Response([s.usuario_out(u) for u in consultas.vigilantes_en_turno(excluir=request.usuario)])


# --- Llaveros -----------------------------------------------------------------

@api_view(["GET"])
@permission_classes(VIGILANTE)
def llavero_por_codigo(request, codigo):
    llavero = srv_llaveros.buscar_por_codigo(codigo)
    custodia = srv_llaveros.custodia_activa(llavero)
    return Response({
        "llavero": s.llavero_out(llavero),
        "custodio": s.usuario_out(custodia.usuario) if custodia else None,
        "es_mio": bool(custodia and custodia.usuario_id == request.usuario.pk),
        "disponible": custodia is None and llavero.estado == EstadoLlavero.DISPONIBLE,
    })


@api_view(["GET"])
@permission_classes(VIGILANTE)
def mis_llaveros(request):
    return Response([s.custodia_out(c) for c in consultas.mis_llaveros(request.usuario)])


@api_view(["POST"])
@permission_classes(VIGILANTE)
def retirar(request):
    d = _datos(s.CodigoIn, request)
    custodia, movimiento = srv_llaveros.retirar(request.usuario, d["codigo"], Origen.API)
    return Response({"custodia": s.custodia_out(custodia), "id_movimiento": movimiento.pk if movimiento else None},
                    status=status.HTTP_201_CREATED)


@api_view(["POST"])
@permission_classes(VIGILANTE)
def devolver(request):
    d = _datos(s.DevolverIn, request)
    custodia = srv_llaveros.devolver(request.usuario, d["codigo"], d["resultado"], d.get("observacion"), Origen.API)
    return Response({"estado": "esperando_tesorero", "custodia": s.custodia_out(custodia)}, status=status.HTTP_202_ACCEPTED)


@api_view(["POST"])
@permission_classes(VIGILANTE)
def reportar_extravio(request):
    d = _datos(s.ExtravioIn, request)
    incidencia = srv_llaveros.reportar_extravio(request.usuario, d["codigo"], d["descripcion"], Origen.API)
    return Response({"id_incidencia": incidencia.pk, "codigo": d["codigo"].strip()}, status=status.HTTP_201_CREATED)


@api_view(["POST"])
@permission_classes(VIGILANTE)
def devolver_cancelar(request):
    d = _datos(s.CodigoIn, request)
    custodia = srv_llaveros.cancelar_devolucion(request.usuario, d["codigo"], Origen.API)
    return Response({"custodia": s.custodia_out(custodia)})


# --- Traspasos ----------------------------------------------------------------

@api_view(["POST"])
@permission_classes(VIGILANTE)
def traspaso_crear(request):
    d = _datos(s.CrearTraspasoIn, request)
    traspaso, token = srv_traspasos.crear(
        request.usuario, d["codigos"], d["id_receptor"], d["latitud"], d["longitud"], d["precision"], Origen.API,
        simulada=d["ubicacion_simulada"], antiguedad=d["antiguedad_gps_seg"], id_orden=d["id_orden"],
    )
    return Response(s.traspaso_out(traspaso, token), status=status.HTTP_201_CREATED)


@api_view(["POST"])
@permission_classes(VIGILANTE)
def traspaso_consultar(request):
    d = _datos(s.TokenIn, request)
    return Response(s.traspaso_out(srv_traspasos.consultar(request.usuario, d["token"])))


@api_view(["POST"])
@permission_classes(VIGILANTE)
def traspaso_confirmar(request):
    d = _datos(s.ConfirmarTraspasoIn, request)
    r = srv_traspasos.confirmar(request.usuario, d["token"], d["latitud"], d["longitud"], d["precision"], Origen.API,
                                metodo_lectura=d["metodo_lectura"], simulada=d["ubicacion_simulada"],
                                antiguedad=d["antiguedad_gps_seg"])
    cuerpo = {"aceptado": r.aceptado, "mensaje": r.mensaje, "distancia_metros": round(r.distancia, 1),
              "traspaso": s.traspaso_out(r.traspaso)}
    return Response(cuerpo, status=status.HTTP_200_OK if r.aceptado else status.HTTP_409_CONFLICT)


@api_view(["GET"])
@permission_classes(VIGILANTE)
def ordenes_traspaso(request):
    """Traspasos programados por tesorería donde el vigilante entrega o recibe (la app los consulta cada ~15 s)."""
    return Response([s.orden_out(o, request.usuario) for o in srv_ordenes.activas_de(request.usuario)])


@api_view(["GET"])
@permission_classes(VIGILANTE)
def traspaso_estado(request, id_traspaso):
    """Estado de un traspaso para sus participantes (el emisor lo consulta mientras muestra el QR)."""
    traspaso = srv_traspasos.estado_para_participante(request.usuario, id_traspaso)
    return Response(s.traspaso_out(traspaso))


@api_view(["POST"])
@permission_classes(VIGILANTE)
def traspaso_cancelar(request, id_traspaso):
    return Response(s.traspaso_out(srv_traspasos.cancelar(request.usuario, id_traspaso, Origen.API)))


# --- Historial ----------------------------------------------------------------

@api_view(["GET"])
@permission_classes(VIGILANTE)
def mis_movimientos(request):
    qs = consultas.movimientos(
        desde=request.query_params.get("desde") or None,
        hasta=request.query_params.get("hasta") or None,
        id_vigilante=request.usuario.pk,
    )[:100]
    return Response([s.movimiento_out(m) for m in consultas.anotar_origen_destino(list(qs))])

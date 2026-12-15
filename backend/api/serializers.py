from rest_framework import serializers

from core.catalogos import MetodoLectura, ResultadoDevolucion, etiqueta
from core.services import llaveros as srv_llaveros, parametros, traspasos as srv_traspasos


# --- Entradas -----------------------------------------------------------------

class LoginIn(serializers.Serializer):
    usuario = serializers.CharField()
    password = serializers.CharField(trim_whitespace=False)


class IniciarTurnoIn(serializers.Serializer):
    id_supervisor = serializers.IntegerField()
    placa = serializers.CharField(required=False, allow_blank=True, max_length=20)


class CodigoIn(serializers.Serializer):
    codigo = serializers.CharField(max_length=100)


class DevolverIn(CodigoIn):
    resultado = serializers.ChoiceField(choices=ResultadoDevolucion.TODOS, default=ResultadoDevolucion.CONFORME)
    observacion = serializers.CharField(required=False, allow_blank=True, max_length=500)


class ExtravioIn(CodigoIn):
    descripcion = serializers.CharField(max_length=500)


class UbicacionIn(serializers.Serializer):
    latitud = serializers.FloatField()
    longitud = serializers.FloatField()
    precision = serializers.FloatField(min_value=0)
    # Huella GPS: Android informa si la ubicación es simulada; la app envía la antigüedad de la lectura.
    ubicacion_simulada = serializers.BooleanField(required=False, default=False)
    antiguedad_gps_seg = serializers.IntegerField(required=False, allow_null=True, default=None, min_value=0)


class CrearTraspasoIn(UbicacionIn):
    codigos = serializers.ListField(child=serializers.CharField(max_length=100), min_length=1)
    id_receptor = serializers.IntegerField()
    # Orden del tesorero que autoriza el traspaso (si se omite, se usa la única orden vigente que calce).
    id_orden = serializers.IntegerField(required=False, allow_null=True, default=None)


class TokenIn(serializers.Serializer):
    token = serializers.CharField(max_length=300)


class ConfirmarTraspasoIn(TokenIn, UbicacionIn):
    metodo_lectura = serializers.ChoiceField(choices=MetodoLectura.TODOS, required=False, allow_null=True, default=None)


# --- Salidas ------------------------------------------------------------------

def usuario_out(u):
    return {"id": u.pk, "nombre": u.nombre, "nombre_usuario": u.nombre_usuario, "rol": u.rol_normalizado} if u else None


def turno_out(t):
    if t is None:
        return None
    return {
        "id": t.pk, "estado": t.estado, "placa": t.placa, "fecha_inicio": t.fecha_inicio, "fecha_fin": t.fecha_entrega,
        "supervisor": usuario_out(t.supervisor),
        # Límite de retiros del turno (los recibidos por traspaso no cuentan).
        "retiros": srv_llaveros.retiros_del_turno(t),
        "max_retiros": parametros.max_retiros_turno(),
    }


def llavero_out(l):
    return {"id": l.pk, "codigo": l.codigo, "descripcion": l.descripcion, "zona": l.zona, "estado": l.estado}


def custodia_out(c):
    return {
        "id": c.pk, "llavero": llavero_out(c.llavero), "custodio": usuario_out(c.usuario), "id_turno": c.turno_id,
        "desde": c.fecha_inicio, "hasta": c.fecha_fin,
        "id_traspaso_pendiente": getattr(c, "id_traspaso_pendiente", None),
        "devolucion_pendiente": c.devolucion_solicitada_en is not None and c.fecha_fin is None,
        "devolucion_solicitada_en": c.devolucion_solicitada_en,
        "devolucion_resultado": c.devolucion_resultado,
    }


def movimiento_out(m):
    return {
        "id": m.pk, "fecha": m.fecha_movimiento, "tipo": m.tipo, "tipo_etiqueta": etiqueta(m.tipo), "llavero": llavero_out(m.llavero),
        "id_turno": m.turno_id, "id_traspaso": m.traspaso_id, "descripcion": m.descripcion, "resultado": m.resultado,
        "origen": usuario_out(getattr(m, "origen", None)), "destino": usuario_out(getattr(m, "destino", None)),
    }


def traspaso_out(t, token=None):
    datos = {
        "id": t.pk, "estado": t.estado, "emisor": usuario_out(t.usuario_entrega), "receptor": usuario_out(t.usuario_recibe),
        "fecha_solicitud": t.fecha_solicitud, "fecha_confirmacion": t.fecha_confirmacion,
        "expira_en": srv_traspasos.expira_en(t),
        "distancia_metros": float(t.distancia_metros) if t.distancia_metros is not None else None,
        "observacion": t.observacion,
        "llaveros": [llavero_out(d.llavero) for d in t.detalle.select_related("llavero")],
    }
    if token:
        datos["token"] = token
    return datos


def orden_out(o, usuario=None):
    """Orden de traspaso programada por el tesorero, vista por uno de sus vigilantes."""
    return {
        "id": o.pk, "estado": o.estado,
        "rol": ("entregar" if usuario and o.vigilante_origen_id == usuario.pk else "recibir") if usuario else None,
        "origen": usuario_out(o.vigilante_origen), "destino": usuario_out(o.vigilante_destino),
        "tesorero": usuario_out(o.tesorero),
        "llaveros": [llavero_out(d.llavero) for d in o.detalle.all()],
        "creada_en": o.fecha_creacion, "vence_en": o.vence_en, "observacion": o.observacion,
    }

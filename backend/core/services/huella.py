"""Huella GPS de los traspasos: ubicaciones de ambos vigilantes y alertas para el supervisor.

Solo lectura. Las alertas no bloquean nada (las reglas que bloquean están en traspasos.py);
señalan traspasos que conviene revisar en el panel.
"""
from dataclasses import dataclass, field

from django.conf import settings
from django.db.models import Prefetch

from core.catalogos import EstadoTraspaso, MetodoLectura, TipoUbicacion, etiqueta
from core.geo import distancia_metros
from core.models import Traspaso, UbicacionTraspaso

from . import parametros

ALTA, MEDIA, INFO = "alta", "media", "info"
_ORDEN = {ALTA: 0, MEDIA: 1, INFO: 2}

# Umbrales de alerta (fracción de los límites que ya bloquean).
FRACCION_PRECISION = 0.6     # precisión peor que 60 % del máximo permitido
FRACCION_DISTANCIA = 0.8     # distancia sobre 80 % del radio de la geocerca
METROS_IDENTICAS = 1.0       # dos teléfonos reales casi nunca reportan el mismo punto exacto
SEGUNDOS_GPS_VIEJO = 60


@dataclass
class Alerta:
    nivel: str
    texto: str


@dataclass
class Huella:
    traspaso: Traspaso
    solicitud: UbicacionTraspaso | None
    confirmacion: UbicacionTraspaso | None
    distancia: float | None
    alertas: list = field(default_factory=list)

    @property
    def nivel(self):
        """Nivel más grave de las alertas (None si no hay)."""
        return min((a.nivel for a in self.alertas), key=_ORDEN.get, default=None)

    @property
    def metodo_lectura(self):
        return self.confirmacion.metodo_lectura if self.confirmacion else None

    def puntos(self):
        """Datos para el mapa (JSON serializable)."""
        salida = []
        for rol, u, persona in (("entrega", self.solicitud, self.traspaso.usuario_entrega),
                                ("recibe", self.confirmacion, self.traspaso.usuario_recibe)):
            if u is None:
                continue
            salida.append({
                "rol": rol,
                "nombre": persona.nombre,
                "lat": float(u.latitud),
                "lon": float(u.longitud),
                "precision": float(u.precision_metros) if u.precision_metros is not None else None,
                "hora": u.fecha_registro.isoformat(),
                "simulada": u.ubicacion_simulada,
            })
        return salida


def _ubicaciones(traspaso):
    cache = getattr(traspaso, "_prefetched_objects_cache", {})
    lista = cache.get("ubicaciones")
    if lista is None:
        lista = list(traspaso.ubicaciones.all())
    por_tipo = {u.tipo_registro: u for u in lista}
    return por_tipo.get(TipoUbicacion.SOLICITUD), por_tipo.get(TipoUbicacion.CONFIRMACION)


def calcular(traspaso):
    solicitud, confirmacion = _ubicaciones(traspaso)
    distancia = None
    if solicitud and confirmacion:
        distancia = distancia_metros(solicitud.latitud, solicitud.longitud, confirmacion.latitud, confirmacion.longitud)
    h = Huella(traspaso, solicitud, confirmacion, distancia)
    a = h.alertas

    if any(u and u.ubicacion_simulada for u in (solicitud, confirmacion)):
        a.append(Alerta(ALTA, "Ubicación simulada informada por el teléfono"))
    if traspaso.estado == EstadoTraspaso.RECHAZADO and traspaso.observacion and "geocerca" in traspaso.observacion.lower():
        a.append(Alerta(ALTA, traspaso.observacion))

    if confirmacion:
        metodo = confirmacion.metodo_lectura
        if metodo in (MetodoLectura.MANUAL, MetodoLectura.PEGADO):
            a.append(Alerta(MEDIA, f"Código {etiqueta(metodo).lower()}: no se escaneó el QR con la cámara"))
        elif metodo is None:
            a.append(Alerta(INFO, "Método de lectura no registrado (traspaso anterior a la huella GPS)"))

    limite_prec = settings.GEOCERCA_PRECISION_MAX_METROS * FRACCION_PRECISION
    for etiqueta_rol, u in (("entrega", solicitud), ("recibe", confirmacion)):
        if u and u.precision_metros is not None and float(u.precision_metros) > limite_prec:
            a.append(Alerta(MEDIA, f"Precisión GPS baja de quien {etiqueta_rol} ({float(u.precision_metros):.0f} m)"))
        if u and u.antiguedad_gps_seg is not None and u.antiguedad_gps_seg > SEGUNDOS_GPS_VIEJO:
            a.append(Alerta(INFO, f"Lectura GPS de quien {etiqueta_rol} con {u.antiguedad_gps_seg} s de antigüedad"))

    if distancia is not None:
        radio = parametros.radio_geocerca()
        if distancia < METROS_IDENTICAS:
            a.append(Alerta(MEDIA, "Ubicaciones idénticas en ambos teléfonos (poco habitual en dos equipos reales)"))
        elif traspaso.estado == EstadoTraspaso.CONFIRMADO and distancia > radio * FRACCION_DISTANCIA:
            a.append(Alerta(MEDIA, f"Distancia cercana al límite ({distancia:.0f} de {radio:g} m)"))

    a.sort(key=lambda x: _ORDEN[x.nivel])
    return h


def traspasos_con_huella(qs=None):
    """Queryset de traspasos con lo necesario para calcular la huella sin consultas extra por fila."""
    qs = qs if qs is not None else Traspaso.objects.all()
    return qs.select_related("usuario_entrega", "usuario_recibe").prefetch_related(
        Prefetch("ubicaciones", queryset=UbicacionTraspaso.objects.all()),
        "detalle__llavero",
    )

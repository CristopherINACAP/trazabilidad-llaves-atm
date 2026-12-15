"""Filtros de presentación del panel: estados, avatares, personas y tipos de movimiento."""
import zlib

from django import template
from django.utils.html import format_html

from core import catalogos

register = template.Library()

# valor (en minúsculas) -> clase de color definida en app.css
_COLOR = {
    # llavero
    "disponible": "c-verde", "asignado": "c-azul", "observado": "c-gris",
    # turno
    "en_curso": "c-azul", "entregado": "c-ambar", "arqueado": "c-verde", "con_diferencias": "c-rojo",
    # traspaso
    "pendiente": "c-ambar", "confirmado": "c-verde", "rechazado": "c-rojo", "cancelado": "c-gris",
    # movimiento / resultado
    "inicio_custodia": "c-azul", "traspaso_confirmado": "c-turquesa", "devolucion": "c-verde",
    "conforme": "c-verde", "con_observacion": "c-ambar", "registrado": "c-verde",
    "incidencia": "c-rojo", "extraviado": "c-rojo", "perdida": "c-rojo", "dano": "c-ambar", "critica": "c-rojo",
    # custodia / incidencia
    "activa": "c-azul", "cerrada": "c-gris", "abierta": "c-rojo", "en_revision": "c-ambar", "resuelta": "c-verde",
    # roles
    "vigilante": "c-azul", "supervisor": "c-violeta", "administrador": "c-turquesa",
    # huella GPS: método de lectura del QR
    "completada": "c-verde", "cancelada": "c-gris", "vencida": "c-gris",
    "camara": "c-verde", "lector": "c-verde", "manual": "c-ambar", "pegado": "c-ambar",
}

_ALERTA = {"alta": ("c-rojo", "bi-exclamation-octagon-fill", "Revisar"),
           "media": ("c-ambar", "bi-exclamation-triangle-fill", "Atención"),
           "info": ("c-gris", "bi-info-circle", "Nota")}


@register.filter
def nivel_alerta(nivel):
    """Insignia para el nivel más grave de la huella GPS ('alta' | 'media' | 'info' | None)."""
    if not nivel:
        return format_html('<span class="estado c-verde">{}</span>', "Sin alertas")
    color, _icono, texto = _ALERTA.get(nivel, _ALERTA["info"])
    return format_html('<span class="estado {}">{}</span>', color, texto)


@register.filter
def color_alerta(nivel):
    return _ALERTA.get(nivel, _ALERTA["info"])[0]


@register.filter
def icono_alerta(nivel):
    return _ALERTA.get(nivel, _ALERTA["info"])[1]
_PULSO = {"en_curso", "pendiente", "abierta", "activa"}

_TIPO_MOV = {
    "inicio_custodia": ("bi-box-arrow-up-right", "c-azul"),
    "traspaso_confirmado": ("bi-arrow-left-right", "c-turquesa"),
    "devolucion": ("bi-box-arrow-in-down-left", "c-verde"),
    "incidencia": ("bi-exclamation-octagon", "c-rojo"),
}
_PALETA_AVATAR = ["#2563eb", "#0d9488", "#7c3aed", "#d97706", "#db2777", "#0891b2", "#16a34a", "#4f46e5"]


@register.filter
def etiqueta(valor):
    return catalogos.etiqueta(valor)


@register.filter
def estado(valor):
    clave = (valor or "").lower()
    clases = f"estado {_COLOR.get(clave, 'c-gris')}" + (" pulso" if clave in _PULSO else "")
    return format_html('<span class="{}">{}</span>', clases, catalogos.etiqueta(valor))


badge = register.filter("badge", estado)


@register.filter
def nombre(usuario, vacio="—"):
    return usuario.nombre if usuario else vacio


@register.filter
def iniciales(usuario):
    texto = getattr(usuario, "nombre", None) or str(usuario or "")
    partes = [p for p in texto.split() if p]
    if not partes:
        return "?"
    return (partes[0][0] + (partes[1][0] if len(partes) > 1 else "")).upper()


def _color_avatar(usuario):
    clave = str(getattr(usuario, "pk", "") or getattr(usuario, "nombre", "") or usuario)
    return _PALETA_AVATAR[zlib.crc32(clave.encode()) % len(_PALETA_AVATAR)]


@register.filter
def avatar(usuario, tam=""):
    if not usuario:
        return ""
    return format_html('<span class="avatar {}" style="--c:{}" title="{}">{}</span>',
                       tam, _color_avatar(usuario), getattr(usuario, "nombre", ""), iniciales(usuario))


@register.filter
def persona(usuario, vacio="Tesorería"):
    """Avatar + nombre; si no hay usuario, muestra la bodega/tesorería."""
    if not usuario:
        return format_html('<span class="persona text-body-secondary"><span class="avatar sm" style="--c:#64748b">'
                           '<i class="bi bi-building"></i></span>{}</span>', vacio)
    return format_html('<span class="persona">{}<span class="detalle">{}</span></span>', avatar(usuario, "sm"), usuario.nombre)


@register.filter
def tipo_mov(tipo):
    icono, color = _TIPO_MOV.get(tipo, ("bi-dot", "c-gris"))
    return format_html('<span class="tipo-mov {}"><span class="ico"><i class="bi {}"></i></span>{}</span>',
                       color, icono, catalogos.etiqueta(tipo))


@register.filter
def color_mov(tipo):
    return _TIPO_MOV.get(tipo, ("", "c-gris"))[1]


@register.filter
def icono_mov(tipo):
    return _TIPO_MOV.get(tipo, ("bi-dot", ""))[0]


@register.filter
def primer_nombre(usuario):
    texto = getattr(usuario, "nombre", None) or ""
    return texto.split()[0] if texto.split() else ""

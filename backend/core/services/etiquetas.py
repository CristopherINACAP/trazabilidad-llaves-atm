"""Etiquetas con código de barras para los llaveros (las imprime el tesorero).

La etiqueta contiene el mismo `codigo` del llavero en Code 128, que es lo que lee la app
(cámara o lector Zebra). Por seguridad la etiqueta NO muestra la descripción ni la zona del ATM:
si el llavero se pierde, quien lo encuentre no sabe qué cajero abre.
"""
from functools import lru_cache

from barcode import Code128
from django.db import transaction
from django.utils.html import escape

from core import bitacora
from core.catalogos import Accion, Origen, Rol

from .turnos import exigir_rol

# Margen blanco obligatorio de Code 128: 10 módulos a cada lado.
MARGEN_MODULOS = 10

# Formatos de impresión: (nombre, columnas, filas, ancho_mm, alto_mm, margen_sup_mm, margen_izq_mm, separación_mm)
FORMATOS = {
    "a4_24": {"nombre": "Hoja A4 · 24 etiquetas de 70 × 37 mm (3 × 8)", "columnas": 3, "filas": 8,
              "ancho": 70, "alto": 37, "margen_sup": 0.5, "margen_izq": 0, "separacion": 0},
    "a4_65": {"nombre": "Hoja A4 · 65 etiquetas de 38 × 21 mm (5 × 13)", "columnas": 5, "filas": 13,
              "ancho": 38.1, "alto": 21.2, "margen_sup": 10.7, "margen_izq": 4.7, "separacion": 2.5},
    "rollo_50x25": {"nombre": "Impresora de etiquetas · rollo de 50 × 25 mm", "columnas": 1, "filas": 1,
                    "ancho": 50, "alto": 25, "margen_sup": 0, "margen_izq": 0, "separacion": 0},
}
FORMATO_PREDETERMINADO = "a4_24"


@lru_cache(maxsize=512)
def svg_code128(codigo):
    """SVG vectorial del código, escalable al ancho de la etiqueta (las barras se estiran de forma uniforme)."""
    modulos = Code128(codigo).build()[0]          # p. ej. "11010010000..." (1 = barra)
    ancho = len(modulos) + 2 * MARGEN_MODULOS
    barras = []
    i = 0
    while i < len(modulos):
        if modulos[i] == "1":
            inicio = i
            while i < len(modulos) and modulos[i] == "1":
                i += 1
            # Coordenadas en módulos; el alto (40) se estira con la etiqueta sin deformar el ancho relativo.
            barras.append(f'<rect x="{MARGEN_MODULOS + inicio}" y="0" width="{i - inicio}" height="40"/>')
        else:
            i += 1
    cuerpo = "".join(barras)
    return (f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {ancho} 40" preserveAspectRatio="none" '
            f'shape-rendering="crispEdges" role="img" aria-label="Código de barras {escape(codigo)}">'
            f'<rect width="{ancho}" height="40" fill="#fff"/><g fill="#000">{cuerpo}</g></svg>')


def modulos_totales(codigo):
    """Ancho del código en módulos (incluye márgenes); sirve para advertir si no cabe con buena calidad."""
    return len(Code128(codigo).build()[0]) + 2 * MARGEN_MODULOS


def preparar_hojas(llaveros, formato=FORMATO_PREDETERMINADO, inicio=1, copias=1):
    """Distribuye las etiquetas en hojas. `inicio` permite empezar en una casilla de una hoja ya usada."""
    f = FORMATOS.get(formato) or FORMATOS[FORMATO_PREDETERMINADO]
    por_hoja = f["columnas"] * f["filas"]
    inicio = max(1, min(int(inicio or 1), por_hoja))
    copias = max(1, min(int(copias or 1), 10))
    celdas = [None] * (inicio - 1)
    for llavero in llaveros:
        for _ in range(copias):
            celdas.append({"codigo": llavero.codigo, "svg": svg_code128(llavero.codigo),
                           "modulos": modulos_totales(llavero.codigo)})
    hojas = [celdas[i:i + por_hoja] for i in range(0, len(celdas), por_hoja)] or [[]]
    for hoja in hojas:
        hoja.extend([None] * (por_hoja - len(hoja)))
    return f, hojas


@transaction.atomic
def registrar_impresion(actor, llaveros, formato, copias, origen=Origen.WEB):
    """Deja en la bitácora quién imprimió etiquetas y de qué llaveros (detecta reimpresiones injustificadas)."""
    exigir_rol(actor, Rol.TESORERO)
    codigos = [l.codigo for l in llaveros]
    bitacora.registrar(actor, "llavero", ",".join(str(l.pk) for l in llaveros)[:200], Accion.UPDATE, origen,
                       "IMPRIMIR_ETIQUETAS", {"llaveros": codigos, "formato": formato, "copias": copias})
    return codigos

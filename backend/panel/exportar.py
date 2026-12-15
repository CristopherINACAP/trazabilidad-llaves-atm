"""Exportación del informe de movimientos a Excel (.xlsx) con diseño corporativo.

Hojas:
  1. Resumen      – portada, indicadores, distribución, resumen por vigilante y gráfico.
  2. Movimientos  – detalle completo con filtros, zebra y colores por tipo.
  3. Serie diaria – datos por día (alimenta el gráfico).
"""
import re
from io import BytesIO

from django.utils import timezone
from openpyxl import Workbook
from openpyxl.chart import BarChart, Reference
from openpyxl.formatting.rule import DataBarRule
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

from core.catalogos import etiqueta

# Paleta
MARINO = "0F1F3D"
AZUL = "1D4ED8"
DORADO = "B08D57"
GRIS_TEXTO = "5B6474"
GRIS_BORDE = "D9DEE8"
FONDO_SUAVE = "F5F7FB"
ZEBRA = "FAFBFD"
COLOR_TIPO = {"inicio_custodia": "2563EB", "traspaso_confirmado": "0D9488", "devolucion": "16A34A"}
TINTE_TIPO = {"inicio_custodia": "EAF1FE", "traspaso_confirmado": "E6F6F4", "devolucion": "E9F7EE"}
FUENTE = "Calibri"

fino = Side(style="thin", color=GRIS_BORDE)
dorado = Side(style="medium", color=DORADO)
BORDE = Border(left=fino, right=fino, top=fino, bottom=fino)


def _f(**kw):
    kw.setdefault("name", FUENTE)
    return Font(**kw)


def _relleno(color):
    return PatternFill("solid", start_color=color, end_color=color)


def _naive(dt):
    return timezone.localtime(dt).replace(tzinfo=None) if dt else None


def _banda_titulo(ws, rango, titulo, subtitulo, alto=34):
    """Banda azul marino con título + filete dorado."""
    ws.merge_cells(rango)
    celda = ws[rango.split(":")[0]]
    celda.value = titulo
    celda.font = _f(size=18, bold=True, color="FFFFFF")
    celda.fill = _relleno(MARINO)
    celda.alignment = Alignment(vertical="center", indent=1)
    fila = celda.row
    ws.row_dimensions[fila].height = alto
    col_ini, col_fin = (re.sub(r"\d", "", c) for c in rango.split(":"))  # solo letras de columna
    for c in ws[f"{col_ini}{fila}:{col_fin}{fila}"][0]:
        c.fill = _relleno(MARINO)
    for c in ws[f"{col_ini}{fila + 1}:{col_fin}{fila + 1}"][0]:
        c.fill = _relleno(DORADO)
    ws.row_dimensions[fila + 1].height = 4
    ws.merge_cells(f"{col_ini}{fila + 2}:{col_fin}{fila + 2}")
    sub = ws[f"{col_ini}{fila + 2}"]
    sub.value = subtitulo
    sub.font = _f(size=10, italic=True, color=GRIS_TEXTO)
    sub.alignment = Alignment(indent=1)
    return fila + 3


def _titulo_seccion(ws, celda, texto, ancho_cols):
    ws[celda] = texto.upper()
    ws[celda].font = _f(size=11, bold=True, color=MARINO)
    fila, col = ws[celda].row, ws[celda].column
    for i in range(ancho_cols):
        ws.cell(row=fila, column=col + i).border = Border(bottom=dorado)
    ws.row_dimensions[fila].height = 22


def _encabezado_tabla(ws, fila, col, titulos):
    for i, t in enumerate(titulos):
        c = ws.cell(row=fila, column=col + i, value=t)
        c.font = _f(size=10, bold=True, color="FFFFFF")
        c.fill = _relleno(AZUL)
        c.alignment = Alignment(horizontal="center" if i else "left", vertical="center", indent=0 if i else 1, wrap_text=True)
        c.border = BORDE
    ws.row_dimensions[fila].height = 24


def construir_excel(datos, filtros, usuario):
    wb = Workbook()
    ahora = timezone.localtime()
    wb.properties.title = "Informe de movimientos · Sistema de Trazabilidad para Llaves ATM"
    wb.properties.creator = "Sistema de Trazabilidad para Llaves ATM"
    wb.properties.subject = "Trazabilidad de llaves ATM"

    periodo = filtros.get("periodo") or "Todo el historial"
    subtitulo = (f"Sistema de Trazabilidad para Llaves ATM   |   Período: {periodo}   |   "
                 f"Generado el {ahora:%d-%m-%Y %H:%M} por {usuario.nombre if usuario else '—'}")

    # ------------------------------------------------------------------ Resumen
    ws = wb.active
    ws.title = "Resumen"
    ws.sheet_view.showGridLines = False
    ws.column_dimensions["A"].width = 2
    for col in "BCDEFG":
        ws.column_dimensions[col].width = 21
    ws.column_dimensions["H"].width = 2
    fila = _banda_titulo(ws, "B2:G2", "Informe de movimientos de llaves ATM", subtitulo, alto=40)

    # Filtros aplicados
    fila += 1
    ws.merge_cells(f"B{fila}:G{fila}")
    ws[f"B{fila}"] = "Filtros aplicados:  " + ("   ·   ".join(filtros.get("detalle") or ["Sin filtros"]))
    ws[f"B{fila}"].font = _f(size=9, color=GRIS_TEXTO)
    ws[f"B{fila}"].fill = _relleno(FONDO_SUAVE)
    ws[f"B{fila}"].alignment = Alignment(indent=1, vertical="center")
    ws.row_dimensions[fila].height = 20

    # Indicadores
    fila += 2
    _titulo_seccion(ws, f"B{fila}", "Resumen ejecutivo", 6)
    r = datos["resumen"]
    kpis = [("Retiros", r["retiros"], "2563EB"), ("Traspasos", r["traspasos"], "0D9488"),
            ("Llaveros traspasados", r["llaveros_traspasados"], "0F766E"), ("Devoluciones", r["devoluciones"], "16A34A"),
            ("Con observación", datos["con_observacion"], "B45309"), ("Total movimientos", datos["total"], MARINO)]
    fila += 2
    for i, (nombre, valor, color) in enumerate(kpis):
        col = 2 + i
        et = ws.cell(row=fila, column=col, value=nombre.upper())
        et.font = _f(size=8, bold=True, color=GRIS_TEXTO)
        et.alignment = Alignment(horizontal="center", vertical="bottom", wrap_text=True)
        va = ws.cell(row=fila + 1, column=col, value=valor)
        va.font = _f(size=24, bold=True, color=color)
        va.alignment = Alignment(horizontal="center", vertical="center")
        for c, borde in ((et, Border(left=fino, right=fino, top=Side(style="thick", color=color))),
                         (va, Border(left=fino, right=fino, bottom=fino))):
            c.fill = _relleno(FONDO_SUAVE)
            c.border = borde
    ws.row_dimensions[fila].height = 28
    ws.row_dimensions[fila + 1].height = 44

    # Distribución por tipo
    fila += 4
    _titulo_seccion(ws, f"B{fila}", "Distribución por tipo de movimiento", 6)
    fila += 2
    _encabezado_tabla(ws, fila, 2, ["Tipo de movimiento", "Cantidad", "Porcentaje"])
    ws.merge_cells(start_row=fila, start_column=5, end_row=fila, end_column=7)
    ws.cell(row=fila, column=5, value="Participación").font = _f(size=10, bold=True, color="FFFFFF")
    for col in range(5, 8):
        ws.cell(row=fila, column=col).fill = _relleno(AZUL)
    inicio_dist = fila + 1
    for nombre, valor, color, pct in datos["distribucion"]:
        fila += 1
        ws.cell(row=fila, column=2, value=nombre).font = _f(size=10, bold=True, color=color.lstrip("#"))
        ws.cell(row=fila, column=3, value=valor).alignment = Alignment(horizontal="center")
        p = ws.cell(row=fila, column=4, value=pct / 100)
        p.number_format = "0.0%"
        p.alignment = Alignment(horizontal="center")
        ws.merge_cells(start_row=fila, start_column=5, end_row=fila, end_column=7)
        ws.cell(row=fila, column=5, value=pct)
        for col in range(2, 8):
            ws.cell(row=fila, column=col).border = BORDE
        ws.row_dimensions[fila].height = 22
    ws.conditional_formatting.add(f"E{inicio_dist}:E{fila}", DataBarRule(start_type="num", start_value=0, end_type="num",
                                                                         end_value=100, color="B08D57", showValue=False))

    # Resumen por vigilante
    fila += 3
    _titulo_seccion(ws, f"B{fila}", "Actividad por vigilante", 6)
    fila += 2
    _encabezado_tabla(ws, fila, 2, ["Vigilante", "Retiros", "Entregados (traspaso)", "Recibidos (traspaso)", "Devoluciones", "Participaciones"])
    tot = {"retiros": 0, "entregados": 0, "recibidos": 0, "devoluciones": 0, "total": 0}
    for i, v in enumerate(datos["por_vigilante"]):
        fila += 1
        valores = [v["vigilante"].nombre, v["retiros"], v["entregados"], v["recibidos"], v["devoluciones"], v["total"]]
        for j, val in enumerate(valores):
            c = ws.cell(row=fila, column=2 + j, value=val)
            c.border = BORDE
            c.font = _f(size=10, bold=(j in (0, 5)), color=MARINO if j in (0, 5) else "1F2937")
            c.alignment = Alignment(horizontal="left" if j == 0 else "center", indent=1 if j == 0 else 0)
            if i % 2:
                c.fill = _relleno(ZEBRA)
        for k in tot:
            tot[k] += v[k]
    fila += 1
    for j, val in enumerate(["TOTAL", tot["retiros"], tot["entregados"], tot["recibidos"], tot["devoluciones"], tot["total"]]):
        c = ws.cell(row=fila, column=2 + j, value=val)
        c.font = _f(size=10, bold=True, color=MARINO)
        c.fill = _relleno("EEF2F8")
        c.border = Border(top=dorado, bottom=fino, left=fino, right=fino)
        c.alignment = Alignment(horizontal="left" if j == 0 else "center", indent=1 if j == 0 else 0)

    # ------------------------------------------------------------ Serie diaria
    wsd = wb.create_sheet("Serie diaria")
    wsd.sheet_view.showGridLines = False
    for col, ancho in zip("ABCDE", (16, 14, 14, 16, 12)):
        wsd.column_dimensions[col].width = ancho
    _encabezado_tabla(wsd, 1, 1, ["Fecha", "Retiros", "Traspasos", "Devoluciones", "Total"])
    for i, (dia, d) in enumerate(datos["serie"], start=2):
        wsd.cell(row=i, column=1, value=dia).number_format = "dd-mm-yyyy"
        for j, k in enumerate(("retiros", "traspasos", "devoluciones"), start=2):
            wsd.cell(row=i, column=j, value=d[k])
        wsd.cell(row=i, column=5, value=f"=SUM(B{i}:D{i})").font = _f(bold=True, color=MARINO)
        for col in range(1, 6):
            wsd.cell(row=i, column=col).border = BORDE
            wsd.cell(row=i, column=col).alignment = Alignment(horizontal="center")
    wsd.freeze_panes = "A2"

    # Gráfico en la hoja Resumen
    if datos["serie"]:
        n = len(datos["serie"]) + 1
        graf = BarChart()
        graf.type = "col"
        graf.grouping = "stacked"
        graf.overlap = 100
        graf.y_axis.majorGridlines = None
        graf.x_axis.delete = False   # openpyxl 3.1 oculta los ejes por defecto
        graf.y_axis.delete = False
        graf.x_axis.number_format = "dd-mm"
        graf.gapWidth = 60
        graf.add_data(Reference(wsd, min_col=2, max_col=4, min_row=1, max_row=n), titles_from_data=True)
        graf.set_categories(Reference(wsd, min_col=1, min_row=2, max_row=n))
        for serie, color in zip(graf.series, ("2563EB", "0D9488", "16A34A")):
            serie.graphicalProperties.solidFill = color
            serie.graphicalProperties.line.solidFill = color
        graf.height, graf.width = 8.5, 24.5
        graf.legend.position = "t"
        fila += 3
        _titulo_seccion(ws, f"B{fila}", "Evolución diaria", 6)
        ws.add_chart(graf, f"B{fila + 2}")
        fila += 20

    fila += 1
    ws.merge_cells(f"B{fila}:G{fila}")
    ws[f"B{fila}"] = ("Documento generado automáticamente por el Sistema de Trazabilidad para Llaves ATM. El historial de movimientos es inmutable "
                      "y está protegido en la base de datos.")
    ws[f"B{fila}"].font = _f(size=8, italic=True, color=GRIS_TEXTO)
    ws[f"B{fila}"].alignment = Alignment(horizontal="center")

    ws.page_setup.orientation = "portrait"
    ws.page_setup.fitToWidth = 1
    ws.page_setup.fitToHeight = 0
    ws.sheet_properties.pageSetUpPr.fitToPage = True
    ws.print_options.horizontalCentered = True
    ws.oddFooter.left.text = "Sistema de Trazabilidad para Llaves ATM · Informe de movimientos"
    ws.oddFooter.right.text = "Página &P de &N"

    # ------------------------------------------------------------- Movimientos
    wsm = wb.create_sheet("Movimientos", 1)
    wsm.sheet_view.showGridLines = False
    columnas = [("N°", 6), ("Fecha", 12), ("Hora", 9), ("Llavero", 15), ("Ubicación del ATM", 36), ("Zona", 17),
                ("Movimiento", 14), ("Desde", 26), ("Hacia", 26), ("Turno", 8), ("Estado / resultado", 18), ("Distancia (m)", 13)]
    ultima = get_column_letter(len(columnas))
    for i, (_, ancho) in enumerate(columnas, start=1):
        wsm.column_dimensions[get_column_letter(i)].width = ancho
    _banda_titulo(wsm, f"A1:{ultima}1", "Detalle de movimientos", subtitulo, alto=32)
    fila_enc = 5
    _encabezado_tabla(wsm, fila_enc, 1, [c for c, _ in columnas])
    for i, m in enumerate(datos["movimientos"], start=1):
        f = fila_enc + i
        fecha = _naive(m.fecha_movimiento)
        if m.traspaso_id:
            estado = etiqueta(m.traspaso.estado)
        elif m.resultado:
            estado = etiqueta(m.resultado)
        else:
            estado = "Registrado"
        dist = float(m.traspaso.distancia_metros) if m.traspaso_id and m.traspaso.distancia_metros is not None else None
        valores = [i, fecha, fecha, m.llavero.codigo, m.llavero.descripcion or "", m.llavero.zona or "",
                   etiqueta(m.tipo), m.origen.nombre if m.origen else "Tesorería",
                   m.destino.nombre if m.destino else ("Extraviado" if getattr(m, "extraviado", False) else "Tesorería"), m.turno_id, estado, dist]
        for j, val in enumerate(valores, start=1):
            c = wsm.cell(row=f, column=j, value=val)
            c.font = _f(size=10, color="1F2937")
            c.border = Border(bottom=fino)
            c.alignment = Alignment(vertical="center", horizontal="center" if j in (1, 2, 3, 10, 12) else "left")
            if i % 2 == 0:
                c.fill = _relleno(ZEBRA)
        wsm.cell(row=f, column=2).number_format = "dd-mm-yyyy"
        wsm.cell(row=f, column=3).number_format = "hh:mm:ss"
        wsm.cell(row=f, column=4).font = _f(size=10, bold=True, color=MARINO)
        wsm.cell(row=f, column=12).number_format = "0.0"
        tipo = wsm.cell(row=f, column=7)
        tipo.font = _f(size=10, bold=True, color=COLOR_TIPO.get(m.tipo, "1F2937"))
        tipo.fill = _relleno(TINTE_TIPO.get(m.tipo, "FFFFFF"))
        tipo.alignment = Alignment(horizontal="center", vertical="center")
        wsm.row_dimensions[f].height = 19
    ult_fila = fila_enc + max(len(datos["movimientos"]), 1)
    wsm.auto_filter.ref = f"A{fila_enc}:{ultima}{ult_fila}"
    wsm.freeze_panes = f"B{fila_enc + 1}"
    if datos["truncado"]:
        c = wsm.cell(row=ult_fila + 2, column=1, value="Nota: el detalle se limitó a los primeros 5.000 movimientos; acote el período para ver el resto.")
        c.font = _f(size=9, italic=True, color="B45309")
    wsm.page_setup.orientation = "landscape"
    wsm.page_setup.fitToWidth = 1
    wsm.page_setup.fitToHeight = 0
    wsm.sheet_properties.pageSetUpPr.fitToPage = True
    wsm.print_title_rows = f"{fila_enc}:{fila_enc}"
    wsm.oddFooter.left.text = "Sistema de Trazabilidad para Llaves ATM · Detalle de movimientos"
    wsm.oddFooter.right.text = "Página &P de &N"

    wb.active = 0
    salida = BytesIO()
    wb.save(salida)
    return salida.getvalue()

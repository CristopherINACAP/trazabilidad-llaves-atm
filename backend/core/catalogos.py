"""Catálogo único de valores de texto, alineado con los CHECK reales de Supabase
(verificados con sql/00_diagnostico.sql el 2026-11-19).

Si la base cambia, se ajusta SOLO aquí (y en sql/01_cambios_mvp.sql).
"""


class _Catalogo:
    do_not_call_in_templates = True  # permite usar cat.EstadoTurno.X en templates


class Rol(_Catalogo):
    VIGILANTE = "vigilante"
    TESORERO = "supervisor"          # el rol 'supervisor' existente cumple la función de tesorero
    ADMINISTRADOR = "administrador"  # agregado por sql/01_cambios_mvp.sql
    WEB = (TESORERO, ADMINISTRADOR)
    TODOS = (VIGILANTE, TESORERO, ADMINISTRADOR)


class EstadoLlavero(_Catalogo):     # CHECK estado_llavero_valido
    DISPONIBLE = "Disponible"
    ASIGNADO = "Asignado"            # en custodia
    OBSERVADO = "Observado"          # desactivado: no puede retirarse
    TODOS = (DISPONIBLE, ASIGNADO, OBSERVADO)


class EstadoTurno(_Catalogo):       # CHECK turno_estado_check
    EN_CURSO = "en_curso"
    ENTREGADO = "entregado"          # finalizado por el vigilante, pendiente de arqueo
    ARQUEADO = "arqueado"            # conciliado por el supervisor/tesorero
    ABIERTOS = (EN_CURSO, ENTREGADO)  # índice turno_vigilante_abierto_unico
    TODOS = (EN_CURSO, ENTREGADO, ARQUEADO)


class EstadoTraspaso(_Catalogo):    # CHECK traspaso_estado_check
    PENDIENTE = "pendiente"
    CONFIRMADO = "confirmado"
    RECHAZADO = "rechazado"          # fuera de geocerca
    CANCELADO = "cancelado"          # cancelado por el emisor o QR expirado
    TODOS = (PENDIENTE, CONFIRMADO, RECHAZADO, CANCELADO)


class EstadoOrdenTraspaso(_Catalogo):  # CHECK orden_traspaso_estado_check (sql/07)
    PENDIENTE = "pendiente"          # programada por el tesorero; habilita el QR en la app
    COMPLETADA = "completada"        # el traspaso se confirmó
    CANCELADA = "cancelada"          # anulada por un tesorero
    VENCIDA = "vencida"              # superó el plazo sin ejecutarse
    TODOS = (PENDIENTE, COMPLETADA, CANCELADA, VENCIDA)


class TipoMovimiento(_Catalogo):    # CHECK movimiento_tipo_check
    INICIO_CUSTODIA = "inicio_custodia"      # lo inserta el trigger al crear una custodia
    TRASPASO = "traspaso_confirmado"         # lo inserta atm_interno.confirmar_traspaso
    DEVOLUCION = "devolucion"
    EXTRAVIO = "incidencia"                  # extravío reportado por el vigilante (cierra la custodia)
    TODOS = ("asignacion", INICIO_CUSTODIA, TRASPASO, DEVOLUCION, EXTRAVIO, "ajuste")


class FiltroMovimiento(_Catalogo):
    """Tipos de negocio para filtros/reportes. 'retiro' = inicio_custodia que no proviene de un traspaso."""
    RETIRO = "retiro"
    TRASPASO = "traspaso"
    DEVOLUCION = "devolucion"
    EXTRAVIO = "extravio"
    TODOS = (RETIRO, TRASPASO, DEVOLUCION, EXTRAVIO)


class ResultadoDevolucion(_Catalogo):  # CHECK agregado en sql/01_cambios_mvp.sql
    CONFORME = "conforme"
    CON_OBSERVACION = "con_observacion"
    TODOS = (CONFORME, CON_OBSERVACION)


class RecepcionDevolucion(_Catalogo):
    """Decisión del tesorero al recibir (o no) un llavero devuelto."""
    CONFORME = "conforme"      # llegó bien: se cierra la custodia
    DANADO = "danado"          # llegó dañado: se cierra la custodia, incidencia y llavero Observado
    NO_LLEGO = "no_llego"      # no llegó: se anula la solicitud y sigue a nombre del vigilante
    TODOS = (CONFORME, DANADO, NO_LLEGO)


class TipoUbicacion(_Catalogo):     # CHECK ubicacion_traspaso_tipo_registro_check
    SOLICITUD = "solicitud"
    CONFIRMACION = "confirmacion"


FUENTE_GPS = "gps"                   # CHECK ubicacion_traspaso_fuente_check


class MetodoLectura(_Catalogo):     # CHECK ubicacion_traspaso_metodo_lectura_check (sql/03)
    CAMARA = "camara"                # QR leído con la cámara (lo esperado)
    LECTOR = "lector"                # lector de códigos integrado (Zebra, DataWedge) — sql/06
    MANUAL = "manual"                # código escrito a mano
    PEGADO = "pegado"                # código pegado desde el portapapeles
    FISICOS = (CAMARA, LECTOR)       # lectura física del QR: sin alerta
    TODOS = (CAMARA, LECTOR, MANUAL, PEGADO)


class Origen(_Catalogo):            # CHECK auditoria_origen_check
    API = "api"                      # Flutter
    WEB = "app"                      # panel web
    SISTEMA = "sistema"


class Accion(_Catalogo):            # CHECK auditoria_accion_check
    INSERT = "INSERT"
    UPDATE = "UPDATE"


class Incidencia(_Catalogo):        # CHECKs de incidencia
    TIPO_PERDIDA = "perdida"
    TIPO_DANO = "dano"
    PRIORIDAD_MEDIA = "media"
    PRIORIDAD_CRITICA = "critica"
    TIPO_OTRO = "otro"
    ABIERTA = "abierta"
    EN_REVISION = "en_revision"
    RESUELTA = "resuelta"
    PENDIENTES = (ABIERTA, EN_REVISION)
    PRIORIDAD_ALTA = "alta"


ETIQUETAS = {
    "inicio_custodia": "Retiro",
    "traspaso_confirmado": "Traspaso",
    "devolucion": "Devolución",
    "incidencia": "Extravío",
    "extravio": "Extravío",
    "extraviado": "Extraviado",
    "perdida": "Pérdida",
    "dano": "Daño",
    "critica": "Crítica",
    "retiro": "Retiro",
    "traspaso": "Traspaso",
    "en_curso": "En curso",
    "entregado": "Entregado (por arquear)",
    "arqueado": "Arqueado",
    "con_observacion": "Con observación",
    "en_revision": "En revisión",
    "supervisor": "Supervisor / Tesorero",
    "completada": "Completada",
    "vencida": "Vencida",
    "camara": "Cámara",
    "lector": "Lector Zebra",
    "manual": "Escrito a mano",
    "pegado": "Pegado",
}


def etiqueta(valor):
    """Texto legible para pantallas: 'en_curso' -> 'En curso'."""
    valor = valor or ""
    return ETIQUETAS.get(valor) or valor.replace("_", " ").capitalize()

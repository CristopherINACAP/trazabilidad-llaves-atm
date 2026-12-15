"""Modelos sobre las tablas EXISTENTES en Supabase.

Todos son managed=False: Django no crea ni altera estas tablas. Los cambios de
esquema se aplican con los scripts de backend/sql/.

Las restricciones de Meta replican las que YA existen en Supabase (mismos
nombres). Solo se crean en la base de pruebas, para que las pruebas fallen
igual que fallaría la base real.
"""
from django.db import models
from django.db.models import Q

from .catalogos import (EstadoLlavero, EstadoOrdenTraspaso, EstadoTraspaso, EstadoTurno, Incidencia as Inc, MetodoLectura, Origen,
                        ResultadoDevolucion, Rol, TipoMovimiento, TipoUbicacion)


def _en(campo, valores):
    return Q(**{f"{campo}__in": list(valores)})


class Usuario(models.Model):
    id_usuario = models.BigAutoField(primary_key=True)
    nombre = models.TextField()
    nombre_usuario = models.TextField(unique=True)
    rol = models.TextField()
    activo = models.BooleanField(default=True)
    auth_uid = models.UUIDField(null=True, blank=True)

    class Meta:
        managed = False
        db_table = "usuario"
        ordering = ["nombre"]
        constraints = [models.CheckConstraint(condition=_en("rol", Rol.TODOS), name="usuario_rol_check")]

    def __str__(self):
        return self.nombre

    @property
    def rol_normalizado(self):
        return (self.rol or "").strip().lower()


class ParametroSistema(models.Model):
    """Parámetros de negocio editables por el administrador (sql/04). Sin fila: se usa el valor de .env."""
    clave = models.TextField(primary_key=True)
    valor = models.TextField()
    descripcion = models.TextField(null=True, blank=True)
    actualizado_en = models.DateTimeField()
    usuario_actualiza = models.ForeignKey(Usuario, models.PROTECT, db_column="id_usuario_actualiza", null=True,
                                          blank=True, related_name="+")

    class Meta:
        managed = False
        db_table = "parametro_sistema"


class JornadaTesorero(models.Model):
    """Jornada de trabajo del tesorero (sql/05): solo con jornada abierta puede ser elegido al iniciar un turno."""
    id_jornada = models.BigAutoField(primary_key=True)
    usuario = models.ForeignKey(Usuario, models.PROTECT, db_column="id_usuario", related_name="jornadas")
    fecha_inicio = models.DateTimeField()
    fecha_fin = models.DateTimeField(null=True, blank=True)

    class Meta:
        managed = False
        db_table = "jornada_tesorero"
        ordering = ["-fecha_inicio"]
        constraints = [models.UniqueConstraint(fields=["usuario"], condition=Q(fecha_fin__isnull=True),
                                               name="jornada_tesorero_abierta_unica")]


class Llavero(models.Model):
    id_llavero = models.BigAutoField(primary_key=True)
    codigo = models.TextField(unique=True)
    descripcion = models.TextField(null=True, blank=True)
    zona = models.TextField(null=True, blank=True)
    estado = models.TextField(default=EstadoLlavero.DISPONIBLE)

    class Meta:
        managed = False
        db_table = "llavero"
        ordering = ["codigo"]
        constraints = [models.CheckConstraint(condition=_en("estado", EstadoLlavero.TODOS), name="estado_llavero_valido")]

    def __str__(self):
        return self.codigo


class Turno(models.Model):
    id_turno = models.BigAutoField(primary_key=True)
    vigilante = models.ForeignKey(Usuario, models.PROTECT, db_column="id_vigilante", related_name="turnos")
    supervisor = models.ForeignKey(Usuario, models.PROTECT, db_column="id_supervisor", related_name="turnos_supervisados")
    placa = models.TextField(null=True, blank=True)
    fecha_inicio = models.DateTimeField()
    fecha_entrega = models.DateTimeField(null=True, blank=True)   # fin del turno
    fecha_arqueo = models.DateTimeField(null=True, blank=True)    # conciliación
    estado = models.TextField(default=EstadoTurno.EN_CURSO)
    reporte_final = models.TextField(null=True, blank=True)

    class Meta:
        managed = False
        db_table = "turno"
        ordering = ["-fecha_inicio"]
        constraints = [
            models.CheckConstraint(condition=_en("estado", EstadoTurno.TODOS), name="turno_estado_check"),
            models.UniqueConstraint(fields=["vigilante"], condition=_en("estado", EstadoTurno.ABIERTOS),
                                    name="turno_vigilante_abierto_unico"),
        ]

    def __str__(self):
        return f"Turno #{self.id_turno}"


class TurnoLlavero(models.Model):
    """Llaveros que pasaron por un turno. devuelto_arqueo = verificado físicamente en el arqueo."""

    id_turno_llavero = models.BigAutoField(primary_key=True)
    turno = models.ForeignKey(Turno, models.PROTECT, db_column="id_turno", related_name="turno_llaveros")
    llavero = models.ForeignKey(Llavero, models.PROTECT, db_column="id_llavero", related_name="turno_llaveros")
    fecha_asignacion = models.DateTimeField()
    devuelto_arqueo = models.BooleanField(default=False)

    class Meta:
        managed = False
        db_table = "turno_llavero"
        constraints = [models.UniqueConstraint(fields=["turno", "llavero"], name="turno_llavero_unico")]


class Custodia(models.Model):
    id_custodia = models.BigAutoField(primary_key=True)
    llavero = models.ForeignKey(Llavero, models.PROTECT, db_column="id_llavero", related_name="custodias")
    usuario = models.ForeignKey(Usuario, models.PROTECT, db_column="id_usuario", related_name="custodias")
    turno = models.ForeignKey(Turno, models.PROTECT, db_column="id_turno", related_name="custodias")
    fecha_inicio = models.DateTimeField()
    fecha_fin = models.DateTimeField(null=True, blank=True)  # NULL = custodia activa
    observacion = models.TextField(null=True, blank=True)
    # Solicitud de devolución del vigilante, a la espera de la recepción del tesorero (sql/02).
    devolucion_solicitada_en = models.DateTimeField(null=True, blank=True)
    devolucion_resultado = models.TextField(null=True, blank=True)
    devolucion_observacion = models.TextField(null=True, blank=True)

    class Meta:
        managed = False
        db_table = "custodia"
        ordering = ["-fecha_inicio"]
        constraints = [
            models.UniqueConstraint(fields=["llavero"], condition=Q(fecha_fin__isnull=True), name="custodia_llavero_activa_unica"),
            models.CheckConstraint(condition=Q(devolucion_resultado__isnull=True) | _en("devolucion_resultado", ResultadoDevolucion.TODOS),
                                   name="custodia_devolucion_resultado_check"),
        ]

    @property
    def activa(self):
        return self.fecha_fin is None

    @property
    def devolucion_pendiente(self):
        return self.fecha_fin is None and self.devolucion_solicitada_en is not None


class Traspaso(models.Model):
    id_traspaso = models.BigAutoField(primary_key=True)
    usuario_entrega = models.ForeignKey(Usuario, models.PROTECT, db_column="id_usuario_entrega", related_name="traspasos_entregados")
    usuario_recibe = models.ForeignKey(Usuario, models.PROTECT, db_column="id_usuario_recibe", related_name="traspasos_recibidos")
    fecha_solicitud = models.DateTimeField()
    fecha_confirmacion = models.DateTimeField(null=True, blank=True)
    estado = models.TextField(default=EstadoTraspaso.PENDIENTE)
    observacion = models.TextField(null=True, blank=True)
    distancia_metros = models.DecimalField(max_digits=12, decimal_places=2, null=True, blank=True)  # sql/01
    # Orden del tesorero que autorizó este intento de traspaso (sql/07).
    orden = models.ForeignKey("OrdenTraspaso", models.PROTECT, db_column="id_orden_traspaso", null=True, blank=True,
                              related_name="intentos")

    class Meta:
        managed = False
        db_table = "traspaso"
        ordering = ["-fecha_solicitud"]
        constraints = [
            models.CheckConstraint(condition=_en("estado", EstadoTraspaso.TODOS), name="traspaso_estado_check"),
            models.CheckConstraint(
                condition=(Q(estado=EstadoTraspaso.CONFIRMADO, fecha_confirmacion__isnull=False)
                           | (~Q(estado=EstadoTraspaso.CONFIRMADO) & Q(fecha_confirmacion__isnull=True))),
                name="confirmacion_traspaso_valida",
            ),
            models.CheckConstraint(condition=~Q(usuario_entrega=models.F("usuario_recibe")), name="usuarios_traspaso_diferentes"),
        ]


class OrdenTraspaso(models.Model):
    """Traspaso programado por el tesorero en el panel (sql/07). Sin una orden vigente la app no habilita el QR."""
    id_orden = models.BigAutoField(primary_key=True)
    tesorero = models.ForeignKey(Usuario, models.PROTECT, db_column="id_tesorero", related_name="ordenes_creadas")
    vigilante_origen = models.ForeignKey(Usuario, models.PROTECT, db_column="id_vigilante_origen",
                                         related_name="ordenes_entregar")
    vigilante_destino = models.ForeignKey(Usuario, models.PROTECT, db_column="id_vigilante_destino",
                                          related_name="ordenes_recibir")
    estado = models.TextField(default=EstadoOrdenTraspaso.PENDIENTE)
    fecha_creacion = models.DateTimeField()
    vence_en = models.DateTimeField()
    fecha_cierre = models.DateTimeField(null=True, blank=True)
    traspaso = models.ForeignKey(Traspaso, models.PROTECT, db_column="id_traspaso", null=True, blank=True,
                                 related_name="+")
    observacion = models.TextField(null=True, blank=True)

    class Meta:
        managed = False
        db_table = "orden_traspaso"
        ordering = ["-fecha_creacion"]
        constraints = [
            models.CheckConstraint(condition=_en("estado", EstadoOrdenTraspaso.TODOS), name="orden_traspaso_estado_check"),
            models.CheckConstraint(condition=~Q(vigilante_origen=models.F("vigilante_destino")),
                                   name="orden_traspaso_vigilantes_distintos"),
        ]


class OrdenTraspasoLlavero(models.Model):
    id_orden_llavero = models.BigAutoField(primary_key=True)
    orden = models.ForeignKey(OrdenTraspaso, models.PROTECT, db_column="id_orden", related_name="detalle")
    llavero = models.ForeignKey("Llavero", models.PROTECT, db_column="id_llavero", related_name="ordenes_traspaso")

    class Meta:
        managed = False
        db_table = "orden_traspaso_llavero"
        constraints = [models.UniqueConstraint(fields=["orden", "llavero"], name="orden_traspaso_llavero_unico")]


class TraspasoLlavero(models.Model):
    id_traspaso_llavero = models.BigAutoField(primary_key=True)
    traspaso = models.ForeignKey(Traspaso, models.PROTECT, db_column="id_traspaso", related_name="detalle")
    llavero = models.ForeignKey(Llavero, models.PROTECT, db_column="id_llavero", related_name="traspasos")

    class Meta:
        managed = False
        db_table = "traspaso_llavero"
        constraints = [models.UniqueConstraint(fields=["traspaso", "llavero"], name="traspaso_llavero_unico")]


class UbicacionTraspaso(models.Model):
    id_ubicacion = models.BigAutoField(primary_key=True)
    traspaso = models.ForeignKey(Traspaso, models.PROTECT, db_column="id_traspaso", related_name="ubicaciones")
    tipo_registro = models.TextField()
    latitud = models.DecimalField(max_digits=10, decimal_places=7)
    longitud = models.DecimalField(max_digits=10, decimal_places=7)
    precision_metros = models.DecimalField(max_digits=10, decimal_places=2, null=True, blank=True)
    fecha_registro = models.DateTimeField()
    fuente = models.TextField()
    observacion = models.TextField(null=True, blank=True)
    # Huella GPS (sql/03)
    metodo_lectura = models.TextField(null=True, blank=True)
    ubicacion_simulada = models.BooleanField(default=False)
    antiguedad_gps_seg = models.IntegerField(null=True, blank=True)

    class Meta:
        managed = False
        db_table = "ubicacion_traspaso"
        constraints = [
            models.UniqueConstraint(fields=["traspaso", "tipo_registro"], name="ubicacion_evento_unico"),
            models.CheckConstraint(condition=_en("tipo_registro", (TipoUbicacion.SOLICITUD, TipoUbicacion.CONFIRMACION)),
                                   name="ubicacion_traspaso_tipo_registro_check"),
            models.CheckConstraint(condition=Q(metodo_lectura__isnull=True) | _en("metodo_lectura", MetodoLectura.TODOS),
                                   name="ubicacion_traspaso_metodo_lectura_check"),
        ]


class Movimiento(models.Model):
    """Historial inmutable. La aplicación solo inserta movimientos de devolución;
    inicio_custodia y traspaso_confirmado los registra la base de datos."""

    id_movimiento = models.BigAutoField(primary_key=True)
    llavero = models.ForeignKey(Llavero, models.PROTECT, db_column="id_llavero", related_name="movimientos")
    usuario_actor = models.ForeignKey(
        Usuario, models.PROTECT, db_column="id_usuario_actor", null=True, related_name="movimientos_actor"
    )
    turno = models.ForeignKey(Turno, models.PROTECT, db_column="id_turno", null=True, related_name="movimientos")
    traspaso = models.ForeignKey(Traspaso, models.PROTECT, db_column="id_traspaso", null=True, related_name="movimientos")
    tipo = models.TextField()
    descripcion = models.TextField()
    fecha_movimiento = models.DateTimeField()
    usuario_responsable = models.ForeignKey(
        Usuario, models.PROTECT, db_column="id_usuario_responsable", null=True, related_name="movimientos_responsable"
    )
    resultado = models.TextField(null=True, blank=True)  # sql/01

    class Meta:
        managed = False
        db_table = "movimiento"
        ordering = ["-fecha_movimiento", "-id_movimiento"]
        constraints = [
            models.CheckConstraint(condition=_en("tipo", TipoMovimiento.TODOS), name="movimiento_tipo_check"),
            models.CheckConstraint(condition=~Q(tipo=TipoMovimiento.TRASPASO) | Q(traspaso__isnull=False),
                                   name="movimiento_traspaso_valido"),
            models.CheckConstraint(condition=Q(resultado__isnull=True) | _en("resultado", ResultadoDevolucion.TODOS),
                                   name="movimiento_resultado_check"),
            models.UniqueConstraint(fields=["traspaso", "llavero"], condition=Q(tipo=TipoMovimiento.TRASPASO),
                                    name="movimiento_traspaso_unico"),
        ]


class Auditoria(models.Model):
    """Bitácora técnica (también la escriben triggers de la base)."""

    id_auditoria = models.BigAutoField(primary_key=True)
    usuario_actor = models.ForeignKey(Usuario, models.PROTECT, db_column="id_usuario_actor", null=True, related_name="+")
    tabla_afectada = models.TextField()
    id_registro = models.TextField(null=True, blank=True)
    accion = models.TextField()
    datos_anteriores = models.JSONField(null=True, blank=True)
    datos_nuevos = models.JSONField(null=True, blank=True)
    origen = models.TextField()
    detalle = models.TextField(null=True, blank=True)
    fecha_evento = models.DateTimeField()

    class Meta:
        managed = False
        db_table = "auditoria"
        ordering = ["-fecha_evento"]
        constraints = [
            models.CheckConstraint(condition=_en("accion", ("INSERT", "UPDATE", "DELETE")), name="auditoria_accion_check"),
            models.CheckConstraint(condition=_en("origen", ("app", "api", "sql", Origen.SISTEMA)), name="auditoria_origen_check"),
        ]


class Incidencia(models.Model):
    id_incidencia = models.BigAutoField(primary_key=True)
    usuario_reporta = models.ForeignKey(Usuario, models.PROTECT, db_column="id_usuario_reporta", related_name="+")
    llavero = models.ForeignKey(Llavero, models.PROTECT, db_column="id_llavero", null=True, related_name="incidencias")
    turno = models.ForeignKey(Turno, models.PROTECT, db_column="id_turno", null=True, related_name="incidencias")
    traspaso = models.ForeignKey(Traspaso, models.PROTECT, db_column="id_traspaso", null=True, related_name="incidencias")
    tipo = models.TextField()
    descripcion = models.TextField()
    prioridad = models.TextField()
    estado = models.TextField()
    fecha_reporte = models.DateTimeField()
    fecha_resolucion = models.DateTimeField(null=True, blank=True)
    observacion_resolucion = models.TextField(null=True, blank=True)

    class Meta:
        managed = False
        db_table = "incidencia"
        ordering = ["-fecha_reporte"]
        constraints = [
            models.CheckConstraint(condition=_en("tipo", ("perdida", "dano", "traspaso_irregular", "otro")),
                                   name="incidencia_tipo_check"),
            models.CheckConstraint(condition=_en("estado", (Inc.ABIERTA, Inc.EN_REVISION, Inc.RESUELTA)),
                                   name="incidencia_estado_check"),
            models.CheckConstraint(condition=_en("prioridad", ("baja", "media", "alta", "critica")),
                                   name="incidencia_prioridad_check"),
        ]

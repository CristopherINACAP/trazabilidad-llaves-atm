"""Consultas de solo lectura compartidas por la API y el panel web.

Semántica de `movimiento` en la base real:
- inicio_custodia: lo inserta el trigger en CADA custodia nueva. Si coincide (mismo
  llavero y misma fecha) con un traspaso_confirmado, es la recepción de un traspaso
  y se oculta para no duplicarlo; si no, es un RETIRO.
- traspaso_confirmado: lo inserta atm_interno.confirmar_traspaso (turno = receptor).
- devolucion: lo inserta la aplicación.
"""
from django.db.models import Count, Exists, OuterRef, Q
from django.utils import timezone

from core.catalogos import EstadoTraspaso, EstadoTurno, FiltroMovimiento, Incidencia as Inc, Rol, TipoMovimiento
from core.models import Custodia, Incidencia, Llavero, Movimiento, Traspaso, Turno, Usuario


def _es_recepcion_de_traspaso():
    return Exists(Movimiento.objects.filter(
        tipo=TipoMovimiento.TRASPASO, llavero=OuterRef("llavero"), fecha_movimiento=OuterRef("fecha_movimiento")
    ))


def movimientos_base():
    """Movimientos de negocio, sin los inicio_custodia derivados de un traspaso."""
    return (
        Movimiento.objects.select_related(
            "llavero", "usuario_actor", "usuario_responsable", "turno",
            "traspaso__usuario_entrega", "traspaso__usuario_recibe",
        )
        .annotate(es_recepcion=_es_recepcion_de_traspaso())
        .exclude(Q(tipo=TipoMovimiento.INICIO_CUSTODIA) & Q(es_recepcion=True))
    )


def filtrar_tipo(qs, tipo):
    if tipo == FiltroMovimiento.RETIRO:
        return qs.filter(tipo=TipoMovimiento.INICIO_CUSTODIA)
    if tipo == FiltroMovimiento.TRASPASO:
        return qs.filter(tipo=TipoMovimiento.TRASPASO)
    if tipo == FiltroMovimiento.DEVOLUCION:
        return qs.filter(tipo=TipoMovimiento.DEVOLUCION)
    if tipo == FiltroMovimiento.EXTRAVIO:
        return qs.filter(tipo=TipoMovimiento.EXTRAVIO)
    return qs


def de_vigilante(qs, id_vigilante):
    return qs.filter(
        Q(usuario_actor_id=id_vigilante) | Q(usuario_responsable_id=id_vigilante) | Q(traspaso__usuario_entrega_id=id_vigilante)
    )


def anotar_origen_destino(movimientos):
    """Agrega .origen y .destino (Usuario o None = bodega) a cada movimiento."""
    for m in movimientos:
        if m.tipo == TipoMovimiento.TRASPASO and m.traspaso_id:
            m.origen, m.destino = m.traspaso.usuario_entrega, m.traspaso.usuario_recibe
        elif m.tipo == TipoMovimiento.DEVOLUCION:
            m.origen, m.destino = m.usuario_actor or m.usuario_responsable, None
        elif m.tipo == TipoMovimiento.EXTRAVIO:
            m.origen, m.destino = m.usuario_actor, None
            m.extraviado = True
        else:  # retiro (inicio_custodia) u otros
            m.origen, m.destino = None, m.usuario_responsable or m.usuario_actor
    return movimientos


def movimientos(desde=None, hasta=None, tipo=None, id_vigilante=None, id_llavero=None, id_turno=None):
    qs = filtrar_tipo(movimientos_base(), tipo)
    if desde:
        qs = qs.filter(fecha_movimiento__date__gte=desde)
    if hasta:
        qs = qs.filter(fecha_movimiento__date__lte=hasta)
    if id_vigilante:
        qs = de_vigilante(qs, id_vigilante)
    if id_llavero:
        qs = qs.filter(llavero_id=id_llavero)
    if id_turno:
        qs = qs.filter(turno_id=id_turno)
    return qs


def resumen_movimientos(qs):
    conteo = dict(qs.order_by().values_list("tipo").annotate(n=Count("pk")))
    traspasos = qs.filter(tipo=TipoMovimiento.TRASPASO).order_by().values("traspaso_id").distinct().count()
    return {
        "retiros": conteo.get(TipoMovimiento.INICIO_CUSTODIA, 0),
        "traspasos": traspasos,
        "llaveros_traspasados": conteo.get(TipoMovimiento.TRASPASO, 0),
        "devoluciones": conteo.get(TipoMovimiento.DEVOLUCION, 0),
        "extravios": conteo.get(TipoMovimiento.EXTRAVIO, 0),
    }


def custodias_activas(id_vigilante=None):
    qs = Custodia.objects.filter(fecha_fin__isnull=True).select_related("llavero", "usuario", "turno")
    if id_vigilante:
        qs = qs.filter(usuario_id=id_vigilante)
    return qs.order_by("fecha_inicio")


def mis_llaveros(usuario):
    custodias = list(custodias_activas(usuario.pk))
    pendientes = dict(
        Traspaso.objects.filter(estado=EstadoTraspaso.PENDIENTE, detalle__llavero__in=[c.llavero for c in custodias])
        .values_list("detalle__llavero_id", "pk")
    )
    for c in custodias:
        c.id_traspaso_pendiente = pendientes.get(c.llavero_id)
    return custodias


def mapa_custodios():
    """{id_llavero: Custodia activa}"""
    return {c.llavero_id: c for c in custodias_activas()}


def historial_llavero(llavero):
    movs = anotar_origen_destino(list(movimientos(id_llavero=llavero.pk).order_by("fecha_movimiento", "id_movimiento")))
    custodias = list(Custodia.objects.filter(llavero=llavero).select_related("usuario", "turno").order_by("fecha_inicio"))
    traspasos = list(
        Traspaso.objects.filter(detalle__llavero=llavero).select_related("usuario_entrega", "usuario_recibe")
        .prefetch_related("ubicaciones").order_by("fecha_solicitud")
    )
    return {"movimientos": movs, "custodias": custodias, "traspasos": traspasos}


def vigilantes():
    return Usuario.objects.filter(rol__iexact=Rol.VIGILANTE).order_by("nombre")


def tesoreros_activos():
    return Usuario.objects.filter(rol__iexact=Rol.TESORERO, activo=True).order_by("nombre")


def vigilantes_en_turno(excluir=None):
    qs = Usuario.objects.filter(rol__iexact=Rol.VIGILANTE, activo=True, turnos__estado=EstadoTurno.EN_CURSO).distinct()
    if excluir is not None:
        qs = qs.exclude(pk=excluir.pk)
    return qs.order_by("nombre")


def turnos(desde=None, hasta=None, id_vigilante=None, estado=None, id_turno=None):
    qs = Turno.objects.select_related("vigilante", "supervisor").annotate(
        con_diferencias=Exists(Incidencia.objects.filter(turno=OuterRef("pk")))
    )
    if id_turno:
        qs = qs.filter(pk=id_turno)
    if desde:
        qs = qs.filter(fecha_inicio__date__gte=desde)
    if hasta:
        qs = qs.filter(fecha_inicio__date__lte=hasta)
    if id_vigilante:
        qs = qs.filter(vigilante_id=id_vigilante)
    if estado:
        qs = qs.filter(estado=estado)
    return qs


def incidencias_pendientes():
    return Incidencia.objects.filter(estado__in=Inc.PENDIENTES).select_related(
        "turno__vigilante", "usuario_reporta", "llavero"
    )


def indicadores_dashboard():
    hoy = timezone.localdate()
    movs_hoy = movimientos_base().filter(fecha_movimiento__date=hoy)
    return {
        "retirados_hoy": movs_hoy.filter(tipo=TipoMovimiento.INICIO_CUSTODIA).count(),
        "en_custodia": Custodia.objects.filter(fecha_fin__isnull=True).count(),
        "traspasos_hoy": Traspaso.objects.filter(estado=EstadoTraspaso.CONFIRMADO, fecha_confirmacion__date=hoy).count(),
        "devoluciones_hoy": movs_hoy.filter(tipo=TipoMovimiento.DEVOLUCION).count(),
        "diferencias_pendientes": Incidencia.objects.filter(estado__in=Inc.PENDIENTES).count(),
        "turnos_activos": Turno.objects.filter(estado=EstadoTurno.EN_CURSO).count(),
        "turnos_por_conciliar": Turno.objects.filter(estado=EstadoTurno.ENTREGADO).count(),
        "por_recibir": Custodia.objects.filter(fecha_fin__isnull=True, devolucion_solicitada_en__isnull=False).count(),
        "llaveros_total": Llavero.objects.count(),
    }


def actividad_semanal(dias=7):
    """Retiros, traspasos y devoluciones por día (últimos `dias`), con alturas en % para el gráfico."""
    from datetime import timedelta

    hoy = timezone.localdate()
    desde = hoy - timedelta(days=dias - 1)
    tipos = {TipoMovimiento.INICIO_CUSTODIA: "retiro", TipoMovimiento.TRASPASO: "traspaso",
             TipoMovimiento.DEVOLUCION: "devolucion"}
    serie = {desde + timedelta(days=i): {"retiro": 0, "traspaso": 0, "devolucion": 0} for i in range(dias)}
    filas = movimientos_base().filter(fecha_movimiento__date__gte=desde, tipo__in=tipos).values_list("fecha_movimiento", "tipo")
    for fecha, tipo in filas:
        dia = timezone.localtime(fecha).date()
        if dia in serie:
            serie[dia][tipos[tipo]] += 1
    maximo = max([sum(v.values()) for v in serie.values()] + [1])
    resultado = []
    for dia, conteo in serie.items():
        total = sum(conteo.values())
        resultado.append({
            "fecha": dia, "total": total, "es_hoy": dia == hoy,
            "segmentos": [(t, n, round(n * 100 / maximo, 1)) for t, n in conteo.items() if n],
        })
    return resultado


def datos_informe(qs, limite=5000):
    """Datos completos para exportar (Excel / PDF): detalle, resumen, por vigilante y serie diaria."""
    movs = anotar_origen_destino(list(qs.order_by("fecha_movimiento", "id_movimiento")[:limite]))
    resumen = resumen_movimientos(qs)
    total = resumen["retiros"] + resumen["llaveros_traspasados"] + resumen["devoluciones"]
    distribucion = [
        ("Retiros", resumen["retiros"], "#2563eb"),
        ("Traspasos", resumen["llaveros_traspasados"], "#0d9488"),
        ("Devoluciones", resumen["devoluciones"], "#16a34a"),
    ]
    distribucion = [(n, v, c, round(v * 100 / total, 1) if total else 0) for n, v, c in distribucion]

    por_vigilante, serie = {}, {}
    for m in movs:
        dia = timezone.localtime(m.fecha_movimiento).date()
        d = serie.setdefault(dia, {"retiros": 0, "traspasos": 0, "devoluciones": 0})
        if m.tipo == TipoMovimiento.INICIO_CUSTODIA:
            claves = [(m.destino, "retiros")]
            d["retiros"] += 1
        elif m.tipo == TipoMovimiento.TRASPASO:
            claves = [(m.origen, "entregados"), (m.destino, "recibidos")]
            d["traspasos"] += 1
        elif m.tipo == TipoMovimiento.DEVOLUCION:
            claves = [(m.origen, "devoluciones")]
            d["devoluciones"] += 1
        else:
            claves = []
        for persona, campo in claves:
            if persona is None:
                continue
            fila = por_vigilante.setdefault(persona.pk, {"vigilante": persona, "retiros": 0, "entregados": 0,
                                                         "recibidos": 0, "devoluciones": 0, "observaciones": 0})
            fila[campo] += 1
            if campo == "devoluciones" and m.resultado == "con_observacion":
                fila["observaciones"] += 1
    filas_vig = sorted(por_vigilante.values(), key=lambda f: (-(f["retiros"] + f["recibidos"]), f["vigilante"].nombre))
    for f in filas_vig:
        f["total"] = f["retiros"] + f["entregados"] + f["recibidos"] + f["devoluciones"]
    return {
        "movimientos": movs,
        "truncado": qs.count() > limite,
        "resumen": resumen,
        "total": total,
        "distribucion": distribucion,
        "por_vigilante": filas_vig,
        "serie": sorted(serie.items()),
        "con_observacion": sum(1 for m in movs if m.resultado == "con_observacion"),
    }


def llaveros_extraviados():
    """Ids de llaveros con una incidencia de pérdida sin resolver."""
    return set(Incidencia.objects.filter(tipo=Inc.TIPO_PERDIDA, estado__in=Inc.PENDIENTES, llavero__isnull=False)
               .values_list("llavero_id", flat=True))


def devoluciones_por_recibir():
    """Bandeja del tesorero: solicitudes de devolución aún no recibidas (más antiguas primero)."""
    return (Custodia.objects.filter(fecha_fin__isnull=True, devolucion_solicitada_en__isnull=False)
            .select_related("llavero", "usuario", "turno").order_by("devolucion_solicitada_en"))


def contadores_menu():
    return {
        "por_recibir": devoluciones_por_recibir().count(),
        "por_arquear": Turno.objects.filter(estado=EstadoTurno.ENTREGADO).count(),
        "diferencias": Incidencia.objects.filter(estado__in=Inc.PENDIENTES).count(),
        "traspasos_alerta": traspasos_con_alerta_alta(dias=7),
    }


def traspasos_con_alerta_alta(dias=7):
    """Traspasos recientes cuya huella GPS tiene una alerta grave (GPS simulado o fuera de geocerca)."""
    from datetime import timedelta

    from . import huella  # import local: huella depende de modelos, no de consultas

    desde = timezone.now() - timedelta(days=dias)
    qs = huella.traspasos_con_huella(Traspaso.objects.filter(fecha_solicitud__gte=desde))
    return sum(1 for t in qs if huella.calcular(t).nivel == huella.ALTA)


def buscar_llaveros(texto=None, estado=None):
    qs = Llavero.objects.all()
    if texto:
        qs = qs.filter(Q(codigo__icontains=texto) | Q(descripcion__icontains=texto) | Q(zona__icontains=texto))
    if estado:
        qs = qs.filter(estado=estado)
    return qs

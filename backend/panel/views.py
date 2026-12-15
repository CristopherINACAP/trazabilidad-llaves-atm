"""Vistas del panel web (Django Templates). Solo presentación: las reglas viven en core.services."""
from django.conf import settings
from django.contrib import messages
from django.contrib.auth import views as auth_views
from django.core.paginator import Paginator
from django.db.models import Q
from django.http import HttpResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.urls import reverse
from django.utils import timezone
from django.views.decorators.http import require_POST

from core import bitacora
from core.catalogos import Accion, EstadoTurno, Origen, Rol, etiqueta
from core.models import Llavero, Traspaso, Turno, Usuario
from core.services import arqueos, consultas, etiquetas, huella, jornadas, llaveros as srv_llaveros, ordenes as srv_ordenes, parametros, usuarios as srv_usuarios
from core.services.errores import ReglaNegocioError

from . import forms
from .decorators import rol_requerido

POR_PAGINA = 25
ADMIN = Rol.ADMINISTRADOR
TESORERO = Rol.TESORERO


class LoginView(auth_views.LoginView):
    template_name = "registration/login.html"
    authentication_form = forms.LoginForm
    redirect_authenticated_user = True


def _paginar(request, qs):
    return Paginator(qs, POR_PAGINA).get_page(request.GET.get("page"))


def _query_sin_pagina(request):
    params = request.GET.copy()
    params.pop("page", None)
    return params.urlencode()


@rol_requerido()
def inicio(request):
    return redirect("panel:dashboard")


@rol_requerido()
def dashboard(request):
    actividad = consultas.actividad_semanal()
    return render(request, "dashboard/index.html", {
        "ind": consultas.indicadores_dashboard(),
        "ultimos": consultas.anotar_origen_destino(list(consultas.movimientos()[:10])),
        "incidencias": consultas.incidencias_pendientes()[:5],
        "actividad": actividad,
        "actividad_total": sum(d["total"] for d in actividad),
        "en_custodia": consultas.custodias_activas()[:6],
    })


# --- Llaveros -----------------------------------------------------------------

@rol_requerido()
def llaveros(request):
    filtro = forms.FiltroLlaverosForm(request.GET or None)
    qs = consultas.buscar_llaveros(filtro.valor("q"), filtro.valor("estado"))
    pagina = _paginar(request, qs)
    custodios = consultas.mapa_custodios()
    extraviados = consultas.llaveros_extraviados()
    for llavero in pagina:
        llavero.custodia_activa = custodios.get(llavero.pk)
        llavero.extraviado = llavero.pk in extraviados
    return render(request, "llaveros/lista.html", {"filtro": filtro, "pagina": pagina, "query": _query_sin_pagina(request)})


@rol_requerido(TESORERO)
def llavero_nuevo(request):
    return _llavero_form(request, None)


@rol_requerido(TESORERO)
def llavero_editar(request, pk):
    return _llavero_form(request, get_object_or_404(Llavero, pk=pk))


def _llavero_form(request, llavero):
    inicial = {"codigo": llavero.codigo, "descripcion": llavero.descripcion, "zona": llavero.zona} if llavero else None
    codigo_bloqueado = llavero is not None and srv_llaveros.tiene_historial(llavero)
    datos = request.POST.copy() if request.method == "POST" else None
    if datos is not None and codigo_bloqueado:
        datos["codigo"] = llavero.codigo          # el código con historial no se cambia (etiqueta impresa)
    form = forms.LlaveroForm(datos, initial=inicial)
    if codigo_bloqueado:
        form.fields["codigo"].disabled = True
    if request.method == "POST" and form.is_valid():
        try:
            guardado = srv_llaveros.guardar_llavero(request.usuario, form.cleaned_data, llavero, Origen.WEB)
        except ReglaNegocioError as e:
            form.add_error(None, e.mensaje)
        else:
            messages.success(request, f"Llavero {guardado.codigo} guardado correctamente.")
            destino = reverse("panel:llavero_detalle", args=[guardado.pk])
            return redirect(destino + ("?nuevo=1" if llavero is None else ""))
    return render(request, "llaveros/form.html", {"form": form, "llavero": llavero, "codigo_bloqueado": codigo_bloqueado})


def _llaveros_para_etiquetas(params):
    """Llaveros elegidos: lista de ids, o todos los que cumplen el filtro de la lista."""
    if params.get("todos") == "1":
        return list(consultas.buscar_llaveros(params.get("q") or None, params.get("estado") or None))
    ids = []
    for valor in params.getlist("ids") + (params.get("lista") or "").split(","):
        if str(valor).strip().isdigit():
            ids.append(int(valor))
    orden = {pk: i for i, pk in enumerate(dict.fromkeys(ids))}
    return sorted(Llavero.objects.filter(pk__in=orden), key=lambda l: orden[l.pk])


@rol_requerido(TESORERO)
def llavero_etiquetas(request):
    """GET: opciones y vista previa. POST: registra la impresión en la bitácora y entrega la página para imprimir."""
    params = request.POST if request.method == "POST" else request.GET
    elegidos = _llaveros_para_etiquetas(params)
    formato = params.get("formato") if params.get("formato") in etiquetas.FORMATOS else etiquetas.FORMATO_PREDETERMINADO
    try:
        inicio = int(params.get("inicio") or 1)
        copias = int(params.get("copias") or 1)
    except ValueError:
        inicio, copias = 1, 1
    if not elegidos:
        messages.warning(request, "Seleccione al menos un llavero para imprimir sus etiquetas.")
        return redirect("panel:llaveros")
    f, hojas = etiquetas.preparar_hojas(elegidos, formato, inicio, copias)
    contexto = {"llaveros": elegidos, "formato": formato, "f": f, "hojas": hojas, "formatos": etiquetas.FORMATOS,
                "inicio": inicio, "copias": copias, "lista": ",".join(str(l.pk) for l in elegidos),
                "por_hoja": f["columnas"] * f["filas"]}
    if request.method == "POST":
        etiquetas.registrar_impresion(request.usuario, elegidos, formato, copias, Origen.WEB)
        return render(request, "llaveros/etiquetas_imprimir.html", contexto)
    return render(request, "llaveros/etiquetas.html", contexto)


@rol_requerido()
def llavero_detalle(request, pk):
    llavero = get_object_or_404(Llavero, pk=pk)
    historial = consultas.historial_llavero(llavero)
    historial["traspasos"] = list(historial["traspasos"])
    for t in historial["traspasos"]:
        t.huella = huella.calcular(t)
    return render(request, "llaveros/detalle.html", {
        "llavero": llavero,
        "custodia_activa": srv_llaveros.custodia_activa(llavero),
        "extraviado": llavero.pk in consultas.llaveros_extraviados(),
        **historial,
    })


# --- Traspasos y huella GPS -----------------------------------------------------

@rol_requerido()
def traspasos(request):
    filtro = forms.FiltroTraspasosForm(request.GET or None)
    qs = Traspaso.objects.all()
    if filtro.valor("desde"):
        qs = qs.filter(fecha_solicitud__date__gte=filtro.valor("desde"))
    if filtro.valor("hasta"):
        qs = qs.filter(fecha_solicitud__date__lte=filtro.valor("hasta"))
    if filtro.valor("estado"):
        qs = qs.filter(estado=filtro.valor("estado"))
    if filtro.valor("vigilante"):
        v = filtro.valor("vigilante")
        qs = qs.filter(Q(usuario_entrega_id=v) | Q(usuario_recibe_id=v))
    lista = [huella.calcular(t) for t in huella.traspasos_con_huella(qs)]
    if filtro.valor("alertas") == "con":
        lista = [h for h in lista if h.nivel in (huella.ALTA, huella.MEDIA)]
    resumen = {
        "total": len(lista),
        "alta": sum(1 for h in lista if h.nivel == huella.ALTA),
        "media": sum(1 for h in lista if h.nivel == huella.MEDIA),
        "manual": sum(1 for h in lista if h.metodo_lectura in ("manual", "pegado")),
    }
    return render(request, "traspasos/lista.html", {
        "filtro": filtro, "pagina": _paginar(request, lista), "query": _query_sin_pagina(request), "resumen": resumen,
        "ordenes_pendientes": list(srv_ordenes.pendientes().order_by("vence_en")),
        "ordenes_cerradas": list(srv_ordenes.historial(10)),
    })


@rol_requerido(TESORERO)
def traspaso_programar(request):
    """El tesorero programa un traspaso: quién entrega, quién recibe y qué llaveros. Habilita el QR en la app."""
    en_turno = list(consultas.vigilantes_en_turno())
    datos = request.POST if request.method == "POST" else request.GET
    id_origen = datos.get("origen")
    origen = next((v for v in en_turno if str(v.pk) == str(id_origen)), None)
    disponibles = list(srv_ordenes.llaveros_disponibles_de(origen)) if origen else []
    elegidos = set(datos.getlist("llaveros"))
    if request.method == "POST":
        try:
            orden = srv_ordenes.crear(request.usuario, datos.get("origen"), datos.get("destino"),
                                      datos.getlist("llaveros"), datos.get("observacion"), Origen.WEB)
        except ReglaNegocioError as e:
            messages.error(request, e.mensaje)
        else:
            messages.success(request, f"Traspaso programado: {orden.vigilante_origen.nombre} entrega "
                                      f"{len(elegidos)} llavero{'s' if len(elegidos) != 1 else ''} a "
                                      f"{orden.vigilante_destino.nombre}. Vence a las {timezone.localtime(orden.vence_en):%H:%M}; "
                                      "ambos ya lo ven en la app.")
            return redirect("panel:traspasos")
    return render(request, "traspasos/programar.html", {
        "en_turno": en_turno, "origen": origen, "disponibles": disponibles, "elegidos": elegidos,
        "destinos": [v for v in en_turno if not origen or v.pk != origen.pk],
        "destino_elegido": datos.get("destino") or "", "observacion": datos.get("observacion") or "",
        "vigencia": parametros.vigencia_orden_minutos(),
    })


@require_POST
@rol_requerido(TESORERO)
def orden_cancelar(request, pk):
    try:
        srv_ordenes.cancelar(request.usuario, pk, request.POST.get("motivo"), Origen.WEB)
        messages.success(request, f"Orden de traspaso #{pk} cancelada. Los vigilantes ya no pueden ejecutarla.")
    except ReglaNegocioError as e:
        messages.error(request, e.mensaje)
    return redirect("panel:traspasos")


@rol_requerido()
def traspaso_detalle(request, pk):
    traspaso = get_object_or_404(huella.traspasos_con_huella(), pk=pk)
    h = huella.calcular(traspaso)
    return render(request, "traspasos/detalle.html", {
        "t": traspaso, "h": h, "puntos": h.puntos(),
        "radio": parametros.radio_geocerca(),
        "llaveros": [d.llavero for d in traspaso.detalle.all()],
    })


@require_POST
@rol_requerido(TESORERO)
def llavero_activo(request, pk):
    llavero = get_object_or_404(Llavero, pk=pk)
    activar = request.POST.get("activar") == "1"
    try:
        srv_llaveros.cambiar_activo(request.usuario, llavero, activar, Origen.WEB)
        messages.success(request, f"Llavero {llavero.codigo} {'activado' if activar else 'desactivado'}.")
    except ReglaNegocioError as e:
        messages.error(request, e.mensaje)
    return redirect("panel:llavero_detalle", pk=pk)


@require_POST
@rol_requerido(TESORERO)
def llavero_eliminar(request, pk):
    llavero = get_object_or_404(Llavero, pk=pk)
    try:
        codigo = srv_llaveros.eliminar_llavero(request.usuario, llavero, Origen.WEB)
    except ReglaNegocioError as e:
        messages.error(request, e.mensaje)
        return redirect("panel:llavero_detalle", pk=pk)
    messages.success(request, f"Llavero {codigo} eliminado.")
    return redirect("panel:llaveros")


# --- Administración: usuarios y configuración ---------------------------------

@rol_requerido(ADMIN)
def usuarios(request):
    filtro = forms.FiltroUsuariosForm(request.GET or None)
    lista = list(srv_usuarios.listar(filtro.valor("rol"), filtro.valor("estado"), filtro.valor("q")))
    abiertos = set(Turno.objects.filter(estado__in=EstadoTurno.ABIERTOS).values_list("vigilante_id", flat=True))
    for u in lista:
        u.operando = u.pk in abiertos
    conteo = {r: Usuario.objects.filter(rol__iexact=r, activo=True).count() for r in Rol.TODOS}
    return render(request, "usuarios/lista.html", {"filtro": filtro, "usuarios": lista, "conteo": conteo})


@rol_requerido(ADMIN)
def usuario_nuevo(request):
    rol_inicial = request.GET.get("rol") if request.GET.get("rol") in Rol.TODOS else Rol.VIGILANTE
    form = forms.UsuarioNuevoForm(request.POST or None, initial={"rol": rol_inicial})
    if request.method == "POST" and form.is_valid():
        d = form.cleaned_data
        try:
            u = srv_usuarios.crear(request.usuario, d["nombre"], d["nombre_usuario"], d["rol"], d["clave"], Origen.WEB)
        except ReglaNegocioError as e:
            form.add_error(None, e.mensaje)
        else:
            messages.success(request, f"Usuario {u.nombre_usuario} ({etiqueta(u.rol)}) creado. Ya puede ingresar con su contraseña.")
            return redirect(request.GET.get("volver") == "vigilantes" and "panel:vigilantes" or "panel:usuarios")
    return render(request, "usuarios/form.html", {"form": form, "objeto": None})


@rol_requerido(ADMIN)
def usuario_editar(request, pk):
    objeto = get_object_or_404(Usuario, pk=pk)
    inicial = {"nombre": objeto.nombre, "rol": objeto.rol_normalizado, "activo": objeto.activo}
    form = forms.UsuarioEditarForm(request.POST or None, initial=inicial)
    if request.method == "POST" and form.is_valid():
        d = form.cleaned_data
        try:
            srv_usuarios.editar(request.usuario, objeto, d["nombre"], d["rol"], d["activo"], d.get("clave") or None, Origen.WEB)
        except ReglaNegocioError as e:
            form.add_error(None, e.mensaje)
        else:
            messages.success(request, f"Usuario {objeto.nombre_usuario} actualizado.")
            return redirect(request.GET.get("volver") == "vigilantes" and "panel:vigilantes" or "panel:usuarios")
    return render(request, "usuarios/form.html", {"form": form, "objeto": objeto})


@require_POST
@rol_requerido(ADMIN)
def usuario_eliminar(request, pk):
    objeto = get_object_or_404(Usuario, pk=pk)
    try:
        resultado = srv_usuarios.eliminar(request.usuario, objeto, Origen.WEB)
    except ReglaNegocioError as e:
        messages.error(request, e.mensaje)
    else:
        if resultado == "eliminado":
            messages.success(request, f"Usuario {objeto.nombre_usuario} eliminado.")
        else:
            messages.warning(request, f"{objeto.nombre} tiene historial de operaciones, por lo que no se borra para "
                                      "conservar la trazabilidad: quedó desactivado y ya no puede ingresar.")
    return redirect(request.POST.get("volver") == "vigilantes" and "panel:vigilantes" or "panel:usuarios")


@rol_requerido(ADMIN)
def configuracion(request):
    info, retiros, vigencia = parametros.detalle_radio(), parametros.detalle_retiros(), parametros.detalle_vigencia()
    form = forms.ConfiguracionForm(request.POST or None,
                                   initial={"radio": int(info["valor"]), "max_retiros": retiros["valor"],
                                            "vigencia": vigencia["valor"]})
    if request.method == "POST" and form.is_valid():
        d = form.cleaned_data
        cambios = []
        try:
            if d["radio"] != int(info["valor"]):
                cambios.append(f"distancia máxima de traspaso: {parametros.actualizar_radio(request.usuario, d['radio'], Origen.WEB)} m")
            if d["max_retiros"] != retiros["valor"]:
                cambios.append(f"máximo de retiros por turno: {parametros.actualizar_max_retiros(request.usuario, d['max_retiros'], Origen.WEB)}")
            if d.get("vigencia") and d["vigencia"] != vigencia["valor"]:
                cambios.append(f"vigencia de traspasos programados: {parametros.actualizar_vigencia_orden(request.usuario, d['vigencia'], Origen.WEB)} min")
        except ReglaNegocioError as e:
            form.add_error(None, e.mensaje)
        else:
            if cambios:
                messages.success(request, "Configuración actualizada (" + "; ".join(cambios) + "). Rige desde ahora.")
            else:
                messages.info(request, "No hubo cambios.")
            return redirect("panel:configuracion")
    return render(request, "configuracion/index.html", {"form": form, "info": info, "retiros": retiros, "vigencia": vigencia})


@require_POST
@rol_requerido(TESORERO)
def jornada(request):
    """Inicia o termina la jornada del tesorero (define si los vigilantes pueden elegirlo al iniciar turno)."""
    from django.utils.http import url_has_allowed_host_and_scheme

    try:
        if request.POST.get("accion") == "terminar":
            _, a_cargo = jornadas.terminar(request.usuario, Origen.WEB)
            aviso = (f" Tiene {a_cargo} turno{'s' if a_cargo != 1 else ''} en curso a su cargo: cualquier tesorero "
                     "en jornada puede recibir sus devoluciones y arquearlos.") if a_cargo else ""
            messages.success(request, "Jornada terminada. Ya no aparece para los vigilantes al iniciar turno." + aviso)
        else:
            jornadas.iniciar(request.usuario, Origen.WEB)
            messages.success(request, "Jornada iniciada. Los vigilantes ya pueden elegirlo al iniciar su turno.")
    except ReglaNegocioError as e:
        messages.error(request, e.mensaje)
    destino = request.POST.get("next") or "/"
    if not url_has_allowed_host_and_scheme(destino, allowed_hosts={request.get_host()}):
        destino = "/"
    return redirect(destino)


# --- Custodia, movimientos, turnos, vigilantes --------------------------------

@rol_requerido()
def custodia(request):
    filtro = forms.FiltroCustodiaForm(request.GET or None)
    return render(request, "custodia/lista.html", {
        "filtro": filtro, "custodias": consultas.custodias_activas(filtro.valor("vigilante")),
    })


def _filtros_movimientos(filtro):
    return dict(
        desde=filtro.valor("desde"), hasta=filtro.valor("hasta"), tipo=filtro.valor("tipo"),
        id_vigilante=filtro.valor("vigilante"), id_turno=filtro.valor("turno"),
    )


@rol_requerido()
def movimientos(request):
    filtro = forms.FiltroMovimientosForm(request.GET or None)
    pagina = _paginar(request, consultas.movimientos(**_filtros_movimientos(filtro)))
    consultas.anotar_origen_destino(pagina.object_list)
    return render(request, "movimientos/lista.html", {"filtro": filtro, "pagina": pagina, "query": _query_sin_pagina(request)})


@rol_requerido()
def turnos(request):
    filtro = forms.FiltroTurnosForm(request.GET or None)
    qs = consultas.turnos(filtro.valor("desde"), filtro.valor("hasta"), filtro.valor("vigilante"),
                          filtro.valor("estado"), filtro.valor("turno"))
    return render(request, "turnos/lista.html", {"filtro": filtro, "pagina": _paginar(request, qs), "query": _query_sin_pagina(request)})


@rol_requerido()
def vigilantes(request):
    lista = list(consultas.vigilantes())
    activos = {t.vigilante_id: t for t in Turno.objects.filter(estado=EstadoTurno.EN_CURSO)}
    en_custodia = {}
    for c in consultas.custodias_activas():
        en_custodia[c.usuario_id] = en_custodia.get(c.usuario_id, 0) + 1
    for v in lista:
        v.turno_activo = activos.get(v.pk)
        v.en_custodia = en_custodia.get(v.pk, 0)
    return render(request, "vigilantes/lista.html", {"vigilantes": lista})


# --- Devoluciones por recibir (tesorería) ---------------------------------------

@rol_requerido()
def devoluciones(request):
    if request.method == "POST":
        if request.usuario.rol_normalizado != TESORERO:
            messages.error(request, "Solo un supervisor puede recibir devoluciones.")
            return redirect("panel:devoluciones")
        decision = request.POST.get("decision")
        try:
            custodia, _, incidencia = srv_llaveros.recibir_devolucion(
                request.usuario, int(request.POST.get("id_custodia") or 0), decision,
                request.POST.get("observacion"), Origen.WEB,
            )
        except (ReglaNegocioError, ValueError) as e:
            messages.error(request, getattr(e, "mensaje", "Solicitud inválida."))
        else:
            codigo, persona = custodia.llavero.codigo, custodia.usuario.nombre
            if decision == "no_llego":
                messages.warning(request, f"{codigo}: devolución rechazada. El llavero sigue a nombre de {persona}.")
            elif incidencia:
                messages.warning(request, f"{codigo} recibido con daño. Se abrió la incidencia #{incidencia.pk} y el llavero quedó Observado.")
            else:
                messages.success(request, f"{codigo} recibido en tesorería. Custodia de {persona} cerrada.")
        return redirect("panel:devoluciones")
    return render(request, "devoluciones/lista.html", {
        "pendientes": consultas.devoluciones_por_recibir(),
        "puede_recibir": request.usuario.rol_normalizado == TESORERO,
    })


# --- Auditorías (conciliación) ------------------------------------------------

@rol_requerido()
def auditorias(request):
    datos = request.GET.copy()
    if not datos:
        datos["estado"] = EstadoTurno.ENTREGADO  # por defecto: turnos por arquear
    filtro = forms.FiltroTurnosForm(datos)
    qs = consultas.turnos(filtro.valor("desde"), filtro.valor("hasta"), filtro.valor("vigilante"),
                          filtro.valor("estado"), filtro.valor("turno"))
    return render(request, "auditorias/lista.html", {
        "filtro": filtro, "pagina": _paginar(request, qs), "query": _query_sin_pagina(request),
        "incidencias": consultas.incidencias_pendientes(),
    })


@rol_requerido()
def auditoria_nueva(request):
    id_turno = request.GET.get("turno") or ""
    turno = get_object_or_404(Turno.objects.select_related("vigilante", "supervisor"), pk=int(id_turno) if id_turno.isdigit() else 0)
    resumen = arqueos.resumen_turno(turno)
    form = forms.ArqueoForm(request.POST or None)
    puede_registrar = request.usuario.rol_normalizado == TESORERO and turno.estado == EstadoTurno.ENTREGADO

    if request.method == "POST":
        if not puede_registrar:
            messages.error(request, "Solo un supervisor puede arquear turnos entregados.")
        elif form.is_valid():
            try:
                _, diferencias, _ = arqueos.registrar(
                    request.usuario, turno.pk, request.POST.getlist("verificados"),
                    form.cleaned_data["observacion"], form.cleaned_data["resultado"] == "con_diferencias", Origen.WEB,
                )
            except ReglaNegocioError as e:
                messages.error(request, e.mensaje)
            else:
                if diferencias:
                    messages.warning(request, f"Arqueo registrado con {len(diferencias)} diferencia(s). Se abrió una incidencia.")
                else:
                    messages.success(request, "Arqueo registrado sin diferencias.")
                return redirect("panel:auditorias")

    return render(request, "auditorias/form.html", {
        "turno": turno, "r": resumen, "form": form, "puede_registrar": puede_registrar,
        "verificados": set(request.POST.getlist("verificados")) if request.method == "POST" else None,
    })


@require_POST
@rol_requerido(TESORERO)
def incidencia_resolver(request, pk):
    form = forms.ResolverIncidenciaForm(request.POST)
    try:
        if not form.is_valid():
            raise ReglaNegocioError("Indique cómo se resolvió la diferencia.")
        arqueos.resolver_incidencia(request.usuario, pk, form.cleaned_data["observacion"], Origen.WEB)
        messages.success(request, f"Incidencia #{pk} resuelta.")
    except ReglaNegocioError as e:
        messages.error(request, e.mensaje)
    return redirect("panel:auditorias")


# --- Reportes -----------------------------------------------------------------

def _descripcion_filtros(filtro):
    """Texto legible de los filtros aplicados (para encabezados de Excel/PDF)."""
    desde, hasta = filtro.valor("desde"), filtro.valor("hasta")
    if desde and hasta:
        periodo = f"{desde:%d-%m-%Y} al {hasta:%d-%m-%Y}"
    elif desde:
        periodo = f"desde el {desde:%d-%m-%Y}"
    elif hasta:
        periodo = f"hasta el {hasta:%d-%m-%Y}"
    else:
        periodo = "Todo el historial"
    detalle = [f"Período: {periodo}"]
    if filtro.valor("tipo"):
        detalle.append(f"Tipo: {etiqueta(filtro.valor('tipo'))}")
    if filtro.valor("vigilante"):
        v = Usuario.objects.filter(pk=filtro.valor("vigilante")).first()
        detalle.append(f"Vigilante: {v.nombre if v else filtro.valor('vigilante')}")
    if filtro.valor("turno"):
        detalle.append(f"Turno N° {filtro.valor('turno')}")
    return {"periodo": periodo, "detalle": detalle}


@rol_requerido()
def reporte_excel(request):
    from .exportar import construir_excel

    filtro = forms.FiltroMovimientosForm(request.GET or None)
    datos = consultas.datos_informe(consultas.movimientos(**_filtros_movimientos(filtro)))
    contenido = construir_excel(datos, _descripcion_filtros(filtro), request.usuario)
    nombre = f"informe_trazabilidad_llaves_atm_{timezone.localtime():%Y%m%d_%H%M}.xlsx"
    respuesta = HttpResponse(contenido, content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet")
    respuesta["Content-Disposition"] = f'attachment; filename="{nombre}"'
    bitacora.registrar(request.usuario, "movimiento", None, Accion.UPDATE, Origen.WEB, "EXPORTAR_EXCEL",
                       {"filtros": _descripcion_filtros(filtro)["detalle"], "filas": len(datos["movimientos"])})
    return respuesta


@rol_requerido()
def reporte_imprimir(request):
    filtro = forms.FiltroMovimientosForm(request.GET or None)
    datos = consultas.datos_informe(consultas.movimientos(**_filtros_movimientos(filtro)))
    ahora = timezone.localtime()
    return render(request, "reportes/imprimir.html", {
        "d": datos, "filtros": _descripcion_filtros(filtro), "ahora": ahora,
        "folio": f"INF-{ahora:%Y%m%d-%H%M}", "query": _query_sin_pagina(request),
    })


@rol_requerido()
def reportes(request):
    filtro = forms.FiltroMovimientosForm(request.GET or None)
    qs = consultas.movimientos(**_filtros_movimientos(filtro))
    pagina = _paginar(request, qs)
    consultas.anotar_origen_destino(pagina.object_list)
    return render(request, "reportes/index.html", {
        "filtro": filtro, "resumen": consultas.resumen_movimientos(qs), "pagina": pagina,
        "total": pagina.paginator.count, "query": _query_sin_pagina(request),
    })

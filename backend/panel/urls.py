from django.contrib.auth import views as auth_views
from django.urls import path

from . import views

app_name = "panel"

urlpatterns = [
    path("", views.inicio, name="inicio"),
    path("login/", views.LoginView.as_view(), name="login"),
    path("logout/", auth_views.LogoutView.as_view(), name="logout"),
    path("dashboard/", views.dashboard, name="dashboard"),
    path("llaveros/", views.llaveros, name="llaveros"),
    path("llaveros/nuevo/", views.llavero_nuevo, name="llavero_nuevo"),
    path("llaveros/etiquetas/", views.llavero_etiquetas, name="llavero_etiquetas"),
    path("llaveros/<int:pk>/", views.llavero_detalle, name="llavero_detalle"),
    path("llaveros/<int:pk>/editar/", views.llavero_editar, name="llavero_editar"),
    path("llaveros/<int:pk>/activo/", views.llavero_activo, name="llavero_activo"),
    path("llaveros/<int:pk>/eliminar/", views.llavero_eliminar, name="llavero_eliminar"),
    path("usuarios/", views.usuarios, name="usuarios"),
    path("usuarios/nuevo/", views.usuario_nuevo, name="usuario_nuevo"),
    path("usuarios/<int:pk>/editar/", views.usuario_editar, name="usuario_editar"),
    path("usuarios/<int:pk>/eliminar/", views.usuario_eliminar, name="usuario_eliminar"),
    path("configuracion/", views.configuracion, name="configuracion"),
    path("jornada/", views.jornada, name="jornada"),
    path("custodia/", views.custodia, name="custodia"),
    path("movimientos/", views.movimientos, name="movimientos"),
    path("traspasos/", views.traspasos, name="traspasos"),
    path("traspasos/programar/", views.traspaso_programar, name="traspaso_programar"),
    path("traspasos/ordenes/<int:pk>/cancelar/", views.orden_cancelar, name="orden_cancelar"),
    path("traspasos/<int:pk>/", views.traspaso_detalle, name="traspaso_detalle"),
    path("turnos/", views.turnos, name="turnos"),
    path("vigilantes/", views.vigilantes, name="vigilantes"),
    path("devoluciones/", views.devoluciones, name="devoluciones"),
    path("auditorias/", views.auditorias, name="auditorias"),
    path("auditorias/nueva/", views.auditoria_nueva, name="auditoria_nueva"),
    path("incidencias/<int:pk>/resolver/", views.incidencia_resolver, name="incidencia_resolver"),
    path("reportes/", views.reportes, name="reportes"),
    path("reportes/excel/", views.reporte_excel, name="reporte_excel"),
    path("reportes/imprimir/", views.reporte_imprimir, name="reporte_imprimir"),
]

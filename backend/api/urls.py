from django.urls import path

from . import views

app_name = "api"

urlpatterns = [
    path("salud", views.salud, name="salud"),
    path("auth/login", views.login, name="login"),
    path("auth/logout", views.logout, name="logout"),
    path("auth/me", views.me, name="me"),
    path("turnos/actual", views.turno_actual, name="turno_actual"),
    path("turnos/iniciar", views.turno_iniciar, name="turno_iniciar"),
    path("turnos/finalizar", views.turno_finalizar, name="turno_finalizar"),
    path("supervisores", views.supervisores, name="supervisores"),
    path("vigilantes/en-turno", views.vigilantes_en_turno, name="vigilantes_en_turno"),
    path("llaveros/mios", views.mis_llaveros, name="mis_llaveros"),
    path("llaveros/retirar", views.retirar, name="retirar"),
    path("llaveros/devolver", views.devolver, name="devolver"),
    path("llaveros/devolver/cancelar", views.devolver_cancelar, name="devolver_cancelar"),
    path("llaveros/extravio", views.reportar_extravio, name="reportar_extravio"),
    path("llaveros/<str:codigo>", views.llavero_por_codigo, name="llavero_por_codigo"),
    path("traspasos", views.traspaso_crear, name="traspaso_crear"),
    path("traspasos/ordenes", views.ordenes_traspaso, name="ordenes_traspaso"),
    path("traspasos/consultar", views.traspaso_consultar, name="traspaso_consultar"),
    path("traspasos/confirmar", views.traspaso_confirmar, name="traspaso_confirmar"),
    path("traspasos/<int:id_traspaso>", views.traspaso_estado, name="traspaso_estado"),
    path("traspasos/<int:id_traspaso>/cancelar", views.traspaso_cancelar, name="traspaso_cancelar"),
    path("movimientos", views.mis_movimientos, name="mis_movimientos"),
]

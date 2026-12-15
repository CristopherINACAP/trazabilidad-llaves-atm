"""Administrador: usuarios (vigilantes, tesoreros, administradores) y configuración de la geocerca."""
from django.contrib.auth import get_user_model
from django.test import override_settings
from django.urls import reverse
from rest_framework.authtoken.models import Token

from core.catalogos import Rol
from core.models import Auditoria, ParametroSistema, Usuario
from core.services import llaveros, parametros, traspasos, turnos, usuarios
from core.services.errores import PermisoError, ReglaNegocioError

from .base import A_50_METROS, CLAVE, LAT, LON, EscenarioBase

User = get_user_model()


class UsuariosTests(EscenarioBase):
    def test_crear_vigilante_puede_ingresar_a_la_api(self):
        u = usuarios.crear(self.admin, "Pedro  Pérez Lagos", "PPerez", Rol.VIGILANTE, "clave-segura-1")
        self.assertEqual((u.nombre, u.nombre_usuario, u.rol, u.activo), ("Pedro Pérez Lagos", "pperez", Rol.VIGILANTE, True))
        r = self.client.post("/api/auth/login", {"usuario": "pperez", "password": "clave-segura-1"},
                             content_type="application/json")
        self.assertEqual(r.status_code, 200)
        self.assertTrue(Auditoria.objects.filter(detalle="CREAR_USUARIO", id_registro=str(u.pk)).exists())

    def test_validaciones_al_crear(self):
        with self.assertRaises(ReglaNegocioError):
            usuarios.crear(self.admin, "Duplicado", "vig1", Rol.VIGILANTE, "clave-segura-1")
        with self.assertRaises(ReglaNegocioError):
            usuarios.crear(self.admin, "Corta", "nuevo", Rol.VIGILANTE, "123")
        with self.assertRaises(ReglaNegocioError):
            usuarios.crear(self.admin, "Mal nombre", "con espacio", Rol.VIGILANTE, "clave-segura-1")
        with self.assertRaises(PermisoError):
            usuarios.crear(self.tesorero, "No admin", "otro", Rol.VIGILANTE, "clave-segura-1")

    def test_editar_cambia_clave_y_desactivar_cierra_sesion_de_la_app(self):
        Token.objects.create(user=User.objects.get(username="vig2"))
        usuarios.editar(self.admin, self.v2, "Vigilante Dos Editado", Rol.VIGILANTE, True, "otra-clave-99")
        self.assertTrue(User.objects.get(username="vig2").check_password("otra-clave-99"))
        self.assertFalse(Token.objects.filter(user__username="vig2").exists())
        usuarios.editar(self.admin, self.v2, "Vigilante Dos Editado", Rol.VIGILANTE, False)
        self.v2.refresh_from_db()
        self.assertFalse(self.v2.activo)
        self.assertFalse(User.objects.get(username="vig2").is_active)

    def test_vigilante_con_turno_o_llaveros_no_se_desactiva_ni_elimina(self):
        turnos.iniciar_turno(self.v1, self.tesorero.pk)
        with self.assertRaises(ReglaNegocioError) as e:
            usuarios.editar(self.admin, self.v1, self.v1.nombre, Rol.VIGILANTE, False)
        self.assertEqual(e.exception.codigo, "usuario_con_turno")
        with self.assertRaises(ReglaNegocioError):
            usuarios.eliminar(self.admin, self.v1)
        with self.assertRaises(ReglaNegocioError):
            usuarios.editar(self.admin, self.v1, self.v1.nombre, Rol.TESORERO, True)

    def test_protecciones_del_administrador(self):
        with self.assertRaises(ReglaNegocioError):
            usuarios.editar(self.admin, self.admin, self.admin.nombre, Rol.TESORERO, True)
        with self.assertRaises(ReglaNegocioError):
            usuarios.eliminar(self.admin, self.admin)
        otro = usuarios.crear(self.admin, "Otro Admin", "admin2", Rol.ADMINISTRADOR, "clave-segura-1")
        # Con otro administrador activo sí se puede quitar el rol al segundo; al último, no.
        usuarios.editar(self.admin, otro, otro.nombre, Rol.TESORERO, True)
        with self.assertRaises(ReglaNegocioError):
            usuarios.editar(otro, self.admin, self.admin.nombre, Rol.TESORERO, True)  # otro ya no es admin

    def test_eliminar_sin_historial_borra_y_con_historial_desactiva(self):
        nuevo = usuarios.crear(self.admin, "Sin Historial", "sinhist", Rol.VIGILANTE, "clave-segura-1")
        self.assertEqual(usuarios.eliminar(self.admin, nuevo), "eliminado")
        self.assertFalse(Usuario.objects.filter(pk=nuevo.pk).exists())
        self.assertFalse(User.objects.filter(username="sinhist").exists())

        turnos.iniciar_turno(self.v3, self.tesorero.pk)
        turnos.finalizar_turno(self.v3)
        from core.services import arqueos
        turno = self.v3.turnos.first()
        arqueos.registrar(self.tesorero, turno.pk, [], "Sin novedades")
        self.assertEqual(usuarios.eliminar(self.admin, self.v3), "desactivado")
        self.v3.refresh_from_db()
        self.assertFalse(self.v3.activo)


class ConfiguracionGeocercaTests(EscenarioBase):
    def setUp(self):
        super().setUp()
        turnos.iniciar_turno(self.v1, self.tesorero.pk)
        turnos.iniciar_turno(self.v2, self.tesorero.pk)
        llaveros.retirar(self.v1, "LLV-1")

    @override_settings(GEOCERCA_RADIO_METROS=100)
    def test_el_radio_configurado_rige_en_los_traspasos(self):
        self.assertEqual(parametros.radio_geocerca(), 100)           # sin fila: valor de .env
        parametros.actualizar_radio(self.admin, 30)
        self.assertEqual(parametros.radio_geocerca(), 30)
        self.assertEqual(ParametroSistema.objects.get(clave="geocerca_radio_metros").usuario_actualiza, self.admin)
        _, token = traspasos.crear(self.v1, ["LLV-1"], self.v2.pk, LAT, LON, 5)
        r = traspasos.confirmar(self.v2, token, LAT + A_50_METROS, LON, 5)   # 50 m > 30 m
        self.assertFalse(r.aceptado)
        self.assertTrue(Auditoria.objects.filter(detalle="CONFIGURAR_GEOCERCA").exists())

    def test_validaciones_y_permisos(self):
        for malo in (5, 5000, "abc"):
            with self.assertRaises(ReglaNegocioError):
                parametros.actualizar_radio(self.admin, malo)
        with self.assertRaises(PermisoError):
            parametros.actualizar_radio(self.tesorero, 80)


class AdministracionWebTests(EscenarioBase):
    def _login(self, usuario):
        self.client.post(reverse("panel:login"), {"username": usuario.nombre_usuario, "password": CLAVE})

    def test_admin_gestiona_usuarios_y_configuracion_desde_el_panel(self):
        self._login(self.admin)
        for nombre in ("usuarios", "usuario_nuevo", "configuracion", "vigilantes"):
            self.assertEqual(self.client.get(reverse(f"panel:{nombre}")).status_code, 200, nombre)
        r = self.client.post(reverse("panel:usuario_nuevo") + "?volver=vigilantes", {
            "nombre": "Nuevo Vigilante", "nombre_usuario": "nvig", "rol": Rol.VIGILANTE,
            "clave": "clave-segura-1", "clave2": "clave-segura-1"})
        self.assertRedirects(r, reverse("panel:vigilantes"), fetch_redirect_response=False)
        u = Usuario.objects.get(nombre_usuario="nvig")
        self.assertEqual(self.client.get(reverse("panel:usuario_editar", args=[u.pk])).status_code, 200)
        r = self.client.post(reverse("panel:usuario_editar", args=[u.pk]),
                             {"nombre": "Nuevo Vigilante Dos", "rol": Rol.VIGILANTE, "activo": "on", "clave": "", "clave2": ""})
        self.assertEqual(r.status_code, 302)
        self.assertEqual(Usuario.objects.get(pk=u.pk).nombre, "Nuevo Vigilante Dos")
        self.client.post(reverse("panel:usuario_eliminar", args=[u.pk]))
        self.assertFalse(Usuario.objects.filter(pk=u.pk).exists())
        r = self.client.post(reverse("panel:configuracion"), {"radio": "150", "max_retiros": "10"})
        self.assertEqual(r.status_code, 302)
        self.assertEqual(parametros.radio_geocerca(), 150)
        self.assertContains(self.client.get(reverse("panel:dashboard")), reverse("panel:usuarios"))

    def test_tesorero_no_accede_a_la_administracion(self):
        self._login(self.tesorero)
        for nombre in ("usuarios", "usuario_nuevo", "configuracion"):
            self.assertEqual(self.client.get(reverse(f"panel:{nombre}")).status_code, 403, nombre)
        self.assertNotContains(self.client.get(reverse("panel:dashboard")), reverse("panel:usuarios"))

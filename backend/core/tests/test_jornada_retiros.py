"""Jornada del tesorero (para iniciar turno) y máximo de retiros por turno."""
from datetime import timedelta

from django.test import override_settings
from django.urls import reverse
from django.utils import timezone

from core.catalogos import EstadoLlavero, Rol
from core.models import JornadaTesorero, Llavero, Usuario
from core.services import jornadas, llaveros, parametros, traspasos, turnos
from core.services.errores import PermisoError, ReglaNegocioError

from .base import CLAVE, LAT, LON, EscenarioBase


class JornadaTesoreroTests(EscenarioBase):
    def setUp(self):
        super().setUp()
        self.otro = Usuario.objects.create(nombre_usuario="tes2", nombre="Tesorero Dos", rol=Rol.TESORERO, activo=True)

    def test_solo_se_puede_iniciar_turno_con_un_tesorero_en_jornada(self):
        with self.assertRaises(ReglaNegocioError) as e:
            turnos.iniciar_turno(self.v1, self.otro.pk)
        self.assertEqual(e.exception.codigo, "supervisor_sin_jornada")
        jornadas.iniciar(self.otro)
        self.assertEqual(turnos.iniciar_turno(self.v1, self.otro.pk).supervisor, self.otro)

    def test_lista_de_tesoreros_para_la_app_solo_incluye_los_en_jornada(self):
        self.assertEqual(list(jornadas.tesoreros_en_jornada()), [self.tesorero])
        jornadas.iniciar(self.otro)
        self.assertEqual(set(jornadas.tesoreros_en_jornada()), {self.tesorero, self.otro})
        jornadas.terminar(self.otro)
        self.assertEqual(list(jornadas.tesoreros_en_jornada()), [self.tesorero])

    def test_iniciar_y_terminar_reglas(self):
        with self.assertRaises(ReglaNegocioError):
            jornadas.iniciar(self.tesorero)                     # ya está en jornada
        turnos.iniciar_turno(self.v1, self.tesorero.pk)
        _, a_cargo = jornadas.terminar(self.tesorero)
        self.assertEqual(a_cargo, 1)                            # se le avisa que tiene un turno en curso
        with self.assertRaises(ReglaNegocioError):
            jornadas.terminar(self.tesorero)
        with self.assertRaises(PermisoError):
            jornadas.iniciar(self.v1)

    @override_settings(JORNADA_MAX_HORAS=16)
    def test_jornada_olvidada_vence_y_se_puede_reabrir(self):
        JornadaTesorero.objects.create(usuario=self.otro, fecha_inicio=timezone.now() - timedelta(hours=20))
        self.assertNotIn(self.otro, jornadas.tesoreros_en_jornada())
        jornadas.iniciar(self.otro)                             # cierra la vencida y abre una nueva
        self.assertIn(self.otro, jornadas.tesoreros_en_jornada())
        self.assertEqual(JornadaTesorero.objects.filter(usuario=self.otro, fecha_fin__isnull=True).count(), 1)

    def test_api_supervisores_y_panel(self):
        r = self.client.post("/api/auth/login", {"usuario": "vig1", "password": CLAVE}, content_type="application/json")
        cab = {"HTTP_AUTHORIZATION": f"Token {r.json()['token']}"}
        nombres = [u["nombre"] for u in self.client.get("/api/supervisores", **cab).json()]
        self.assertEqual(nombres, [self.tesorero.nombre])

        self.client.post(reverse("panel:login"), {"username": self.tesorero.nombre_usuario, "password": CLAVE})
        panel = self.client.get(reverse("panel:dashboard"))
        self.assertContains(panel, "Terminar jornada")
        self.assertNotContains(panel, reverse("panel:llavero_nuevo"))      # ya no está en el dashboard
        self.assertContains(self.client.get(reverse("panel:llaveros")), reverse("panel:llavero_nuevo"))
        self.client.post(reverse("panel:jornada"), {"accion": "terminar", "next": "/dashboard/"})
        self.assertIsNone(jornadas.jornada_activa(self.tesorero))
        self.assertContains(self.client.get(reverse("panel:dashboard")), "No ha iniciado su jornada")
        self.assertEqual(self.client.get("/api/supervisores", **cab).json(), [])


class MaximoRetirosTests(EscenarioBase):
    def setUp(self):
        super().setUp()
        for i in range(4, 8):
            Llavero.objects.create(codigo=f"LLV-{i}", estado=EstadoLlavero.DISPONIBLE)
        self.turno = turnos.iniciar_turno(self.v1, self.tesorero.pk)

    @override_settings(MAX_RETIROS_POR_TURNO=10)
    def test_valor_por_defecto_es_10(self):
        self.assertEqual(parametros.max_retiros_turno(), 10)

    def test_no_se_supera_el_maximo_y_los_recibidos_por_traspaso_no_cuentan(self):
        parametros.actualizar_max_retiros(self.admin, 2)
        llaveros.retirar(self.v1, "LLV-1")
        llaveros.retirar(self.v1, "LLV-2")
        self.assertEqual(llaveros.retiros_del_turno(self.turno), 2)
        with self.assertRaises(ReglaNegocioError) as e:
            llaveros.retirar(self.v1, "LLV-4")
        self.assertEqual(e.exception.codigo, "maximo_retiros_turno")
        # Devolver no "libera" cupo: el límite es de retiros en el turno.
        self.devolver(self.v1, "LLV-1")
        with self.assertRaises(ReglaNegocioError):
            llaveros.retirar(self.v1, "LLV-4")
        # Lo recibido por traspaso no cuenta como retiro del receptor.
        t2 = turnos.iniciar_turno(self.v2, self.tesorero.pk)
        llaveros.retirar(self.v2, "LLV-5")
        _, token = traspasos.crear(self.v2, ["LLV-5"], self.v1.pk, LAT, LON, 5)
        self.assertTrue(traspasos.confirmar(self.v1, token, LAT, LON, 5).aceptado)
        self.assertEqual(llaveros.retiros_del_turno(self.turno), 2)
        self.assertEqual(llaveros.retiros_del_turno(t2), 1)

    def test_configuracion_y_api(self):
        with self.assertRaises(ReglaNegocioError):
            parametros.actualizar_max_retiros(self.admin, 0)
        with self.assertRaises(PermisoError):
            parametros.actualizar_max_retiros(self.tesorero, 5)
        llaveros.retirar(self.v1, "LLV-1")
        r = self.client.post("/api/auth/login", {"usuario": "vig1", "password": CLAVE}, content_type="application/json")
        datos = r.json()
        self.assertEqual((datos["turno_activo"]["retiros"], datos["turno_activo"]["max_retiros"]), (1, parametros.max_retiros_turno()))
        self.client.post(reverse("panel:login"), {"username": self.admin.nombre_usuario, "password": CLAVE})
        self.client.post(reverse("panel:configuracion"), {"radio": "100", "max_retiros": "7"})
        self.assertEqual(parametros.max_retiros_turno(), 7)

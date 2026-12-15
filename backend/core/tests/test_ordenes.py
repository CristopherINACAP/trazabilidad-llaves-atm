"""Traspaso programado por el tesorero: sin orden vigente no hay traspaso por QR."""
from datetime import timedelta

from django.urls import reverse
from django.utils import timezone

from core.catalogos import EstadoOrdenTraspaso, EstadoTraspaso
from core.models import Auditoria, Custodia, OrdenTraspaso
from core.services import jornadas, llaveros, ordenes, parametros, traspasos, turnos
from core.services.errores import PermisoError, ReglaNegocioError

from .base import A_50_METROS, CLAVE, LAT, LON, EscenarioBase


class OrdenTraspasoTests(EscenarioBase):
    requiere_orden = True

    def setUp(self):
        super().setUp()
        turnos.iniciar_turno(self.v1, self.tesorero.pk)
        turnos.iniciar_turno(self.v2, self.tesorero.pk)
        llaveros.retirar(self.v1, "LLV-1")
        llaveros.retirar(self.v1, "LLV-2")

    def _orden(self, ids=None):
        return ordenes.crear(self.tesorero, self.v1.pk, self.v2.pk, ids or [self.l1.pk])

    def test_sin_orden_el_traspaso_se_rechaza(self):
        with self.assertRaises(ReglaNegocioError) as e:
            traspasos.crear(self.v1, ["LLV-1"], self.v2.pk, LAT, LON, 8)
        self.assertEqual(e.exception.codigo, "traspaso_sin_orden")
        self.assertEqual(e.exception.status, 403)

    def test_con_orden_el_traspaso_se_ejecuta_y_la_orden_se_completa(self):
        orden = self._orden()
        self.assertEqual(list(ordenes.activas_de(self.v1)), [orden])
        self.assertEqual(list(ordenes.activas_de(self.v2)), [orden])
        t, token = traspasos.crear(self.v1, ["LLV-1"], self.v2.pk, LAT, LON, 8, id_orden=orden.pk)
        self.assertEqual(t.orden_id, orden.pk)
        r = traspasos.confirmar(self.v2, token, LAT + A_50_METROS, LON, 6)
        self.assertTrue(r.aceptado)
        orden.refresh_from_db()
        self.assertEqual((orden.estado, orden.traspaso_id), (EstadoOrdenTraspaso.COMPLETADA, t.pk))
        self.assertEqual(Custodia.objects.get(llavero=self.l1, fecha_fin__isnull=True).usuario, self.v2)
        self.assertEqual(list(ordenes.activas_de(self.v1)), [])

    def test_la_orden_limita_llaveros_y_vigilantes(self):
        self._orden([self.l1.pk])
        with self.assertRaises(ReglaNegocioError):          # LLV-2 no está en la orden
            traspasos.crear(self.v1, ["LLV-1", "LLV-2"], self.v2.pk, LAT, LON, 8)
        turnos.iniciar_turno(self.v3, self.tesorero.pk)
        with self.assertRaises(ReglaNegocioError):          # v3 no es el destino de la orden
            traspasos.crear(self.v1, ["LLV-1"], self.v3.pk, LAT, LON, 8)

    def test_rechazo_por_geocerca_permite_reintentar_mientras_siga_vigente(self):
        orden = self._orden()
        _, token = traspasos.crear(self.v1, ["LLV-1"], self.v2.pk, LAT, LON, 8)
        self.assertFalse(traspasos.confirmar(self.v2, token, LAT + 0.01, LON, 6).aceptado)   # ~1 km
        orden.refresh_from_db()
        self.assertEqual(orden.estado, EstadoOrdenTraspaso.PENDIENTE)
        _, token = traspasos.crear(self.v1, ["LLV-1"], self.v2.pk, LAT, LON, 8)
        self.assertTrue(traspasos.confirmar(self.v2, token, LAT, LON + 0.0002, 6).aceptado)

    def test_vencida_o_cancelada_anula_el_qr_pendiente(self):
        orden = self._orden()
        t, token = traspasos.crear(self.v1, ["LLV-1"], self.v2.pk, LAT, LON, 8)
        OrdenTraspaso.objects.filter(pk=orden.pk).update(vence_en=timezone.now() - timedelta(seconds=1))
        r = traspasos.confirmar(self.v2, token, LAT, LON, 6)
        self.assertFalse(r.aceptado)
        self.assertIn("venció", r.mensaje)
        orden.refresh_from_db()
        t.refresh_from_db()
        self.assertEqual((orden.estado, t.estado), (EstadoOrdenTraspaso.VENCIDA, EstadoTraspaso.CANCELADO))

        orden2 = self._orden([self.l2.pk])
        ordenes.cancelar(self.tesorero, orden2.pk, "Cambio de ruta")
        with self.assertRaises(ReglaNegocioError):
            traspasos.crear(self.v1, ["LLV-2"], self.v2.pk, LAT, LON, 8)
        self.assertTrue(Auditoria.objects.filter(detalle="CANCELAR_ORDEN_TRASPASO").exists())

    def test_validaciones_al_programar(self):
        with self.assertRaises(ReglaNegocioError):          # mismo vigilante
            ordenes.crear(self.tesorero, self.v1.pk, self.v1.pk, [self.l1.pk])
        with self.assertRaises(ReglaNegocioError):          # destino sin turno
            ordenes.crear(self.tesorero, self.v1.pk, self.v3.pk, [self.l1.pk])
        with self.assertRaises(ReglaNegocioError):          # llavero que no tiene el origen
            ordenes.crear(self.tesorero, self.v2.pk, self.v1.pk, [self.l1.pk])
        self._orden([self.l1.pk])
        with self.assertRaises(ReglaNegocioError):          # ya está en otra orden vigente
            self._orden([self.l1.pk])
        with self.assertRaises(PermisoError):
            ordenes.crear(self.admin, self.v1.pk, self.v2.pk, [self.l2.pk])
        jornadas.terminar(self.tesorero)
        with self.assertRaises(ReglaNegocioError):          # sin jornada
            self._orden([self.l2.pk])

    def test_vigencia_configurable(self):
        parametros.actualizar_vigencia_orden(self.admin, 30)
        orden = self._orden()
        self.assertAlmostEqual((orden.vence_en - orden.fecha_creacion).total_seconds(), 1800, delta=2)
        with self.assertRaises(ReglaNegocioError):
            parametros.actualizar_vigencia_orden(self.admin, 5)

    def test_api_y_panel(self):
        r = self.client.post("/api/auth/login", {"usuario": "vig2", "password": CLAVE}, content_type="application/json")
        cab = {"HTTP_AUTHORIZATION": f"Token {r.json()['token']}"}
        self.assertEqual(self.client.get("/api/traspasos/ordenes", **cab).json(), [])
        self.assertTrue(r.json() and self.client.get("/api/auth/me", **cab).json()["configuracion"]["traspaso_requiere_orden"])

        self.client.post(reverse("panel:login"), {"username": self.tesorero.nombre_usuario, "password": CLAVE})
        form = self.client.get(reverse("panel:traspaso_programar"), {"origen": self.v1.pk})
        self.assertContains(form, "LLV-1")
        r = self.client.post(reverse("panel:traspaso_programar"),
                             {"origen": self.v1.pk, "destino": self.v2.pk, "llaveros": [self.l1.pk, self.l2.pk]})
        self.assertRedirects(r, reverse("panel:traspasos"), fetch_redirect_response=False)
        self.assertContains(self.client.get(reverse("panel:traspasos")), "Traspasos programados por tesorería")

        datos = self.client.get("/api/traspasos/ordenes", **cab).json()
        self.assertEqual(len(datos), 1)
        self.assertEqual(datos[0]["rol"], "recibir")
        self.assertEqual(sorted(l["codigo"] for l in datos[0]["llaveros"]), ["LLV-1", "LLV-2"])
        self.assertEqual(datos[0]["origen"]["id"], self.v1.pk)

        orden = OrdenTraspaso.objects.get()
        self.client.post(reverse("panel:orden_cancelar", args=[orden.pk]))
        self.assertEqual(self.client.get("/api/traspasos/ordenes", **cab).json(), [])

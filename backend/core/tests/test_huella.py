"""Huella GPS del traspaso: método de lectura del QR, ubicación simulada, antigüedad y alertas."""
from django.test import override_settings
from django.urls import reverse

from core.catalogos import EstadoTraspaso, MetodoLectura, TipoUbicacion
from core.models import Custodia, UbicacionTraspaso
from core.services import huella, llaveros, traspasos, turnos
from core.services.errores import ReglaNegocioError

from .base import A_50_METROS, CLAVE, LAT, LON, EscenarioBase


class HuellaGpsTests(EscenarioBase):
    def setUp(self):
        super().setUp()
        turnos.iniciar_turno(self.v1, self.tesorero.pk)
        turnos.iniciar_turno(self.v2, self.tesorero.pk)
        llaveros.retirar(self.v1, "LLV-1")

    def _crear(self, **kw):
        return traspasos.crear(self.v1, ["LLV-1"], self.v2.pk, LAT, LON, 10, **kw)

    def _confirmacion(self, traspaso):
        return UbicacionTraspaso.objects.get(traspaso=traspaso, tipo_registro=TipoUbicacion.CONFIRMACION)

    def test_qr_leido_con_camara_a_50_m_no_genera_alertas(self):
        t, token = self._crear(antiguedad=3)
        r = traspasos.confirmar(self.v2, token, LAT + A_50_METROS, LON, 8, metodo_lectura=MetodoLectura.CAMARA, antiguedad=2)
        self.assertTrue(r.aceptado)
        u = self._confirmacion(t)
        self.assertEqual(u.metodo_lectura, MetodoLectura.CAMARA)
        self.assertEqual(u.antiguedad_gps_seg, 2)
        self.assertFalse(u.ubicacion_simulada)
        h = huella.calcular(huella.traspasos_con_huella().get(pk=t.pk))
        self.assertEqual(h.alertas, [])
        self.assertIsNone(h.nivel)
        self.assertEqual([p["rol"] for p in h.puntos()], ["entrega", "recibe"])

    def test_codigo_pegado_se_acepta_con_alerta(self):
        t, token = self._crear()
        r = traspasos.confirmar(self.v2, token, LAT + A_50_METROS, LON, 8, metodo_lectura=MetodoLectura.PEGADO)
        self.assertTrue(r.aceptado)
        h = huella.calcular(t)
        self.assertEqual(h.nivel, huella.MEDIA)
        self.assertTrue(any("pegado" in a.texto for a in h.alertas))

    @override_settings(TRASPASO_PERMITIR_CODIGO_MANUAL=False)
    def test_en_produccion_el_codigo_manual_se_rechaza(self):
        t, token = self._crear()
        with self.assertRaises(ReglaNegocioError) as e:
            traspasos.confirmar(self.v2, token, LAT, LON, 5, metodo_lectura=MetodoLectura.MANUAL)
        self.assertEqual(e.exception.codigo, "codigo_manual_no_permitido")
        t.refresh_from_db()
        self.assertEqual(t.estado, EstadoTraspaso.PENDIENTE)
        self.assertTrue(traspasos.confirmar(self.v2, token, LAT, LON, 5, metodo_lectura=MetodoLectura.CAMARA).aceptado)

    def test_ubicacion_simulada_del_receptor_rechaza_y_deja_evidencia(self):
        t, token = self._crear()
        r = traspasos.confirmar(self.v2, token, LAT, LON, 5, metodo_lectura=MetodoLectura.CAMARA, simulada=True)
        self.assertFalse(r.aceptado)
        t.refresh_from_db()
        self.assertEqual(t.estado, EstadoTraspaso.RECHAZADO)
        self.assertTrue(self._confirmacion(t).ubicacion_simulada)
        # La custodia no cambió de manos.
        self.assertEqual(Custodia.objects.get(llavero=self.l1, fecha_fin__isnull=True).usuario, self.v1)
        self.assertEqual(huella.calcular(t).nivel, huella.ALTA)

    def test_ubicacion_simulada_del_emisor_impide_crear(self):
        with self.assertRaises(ReglaNegocioError) as e:
            self._crear(simulada=True)
        self.assertEqual(e.exception.codigo, "ubicacion_simulada")

    def test_lectura_gps_antigua_se_rechaza(self):
        with self.assertRaises(ReglaNegocioError) as e:
            self._crear(antiguedad=600)
        self.assertEqual(e.exception.codigo, "ubicacion_antigua")

    def test_ubicaciones_identicas_generan_alerta(self):
        t, token = self._crear()
        traspasos.confirmar(self.v2, token, LAT, LON, 5, metodo_lectura=MetodoLectura.CAMARA)
        h = huella.calcular(t)
        self.assertEqual(h.nivel, huella.MEDIA)
        self.assertTrue(any("idénticas" in a.texto for a in h.alertas))


class HuellaApiWebTests(EscenarioBase):
    def setUp(self):
        super().setUp()
        turnos.iniciar_turno(self.v1, self.tesorero.pk)
        turnos.iniciar_turno(self.v2, self.tesorero.pk)
        llaveros.retirar(self.v1, "LLV-1")

    def _token(self, usuario):
        r = self.client.post("/api/auth/login", {"usuario": usuario.nombre_usuario, "password": CLAVE},
                             content_type="application/json")
        return {"HTTP_AUTHORIZATION": f"Token {r.json()['token']}"}

    def test_api_recibe_la_huella_y_el_panel_muestra_el_mapa(self):
        r = self.client.post("/api/traspasos", {
            "codigos": ["LLV-1"], "id_receptor": self.v2.pk, "latitud": LAT, "longitud": LON, "precision": 10,
            "ubicacion_simulada": False, "antiguedad_gps_seg": 4,
        }, content_type="application/json", **self._token(self.v1))
        self.assertEqual(r.status_code, 201, r.content)
        token, id_traspaso = r.json()["token"], r.json()["id"]

        cab = self._token(self.v2)
        malo = self.client.post("/api/traspasos/confirmar", {
            "token": token, "latitud": LAT, "longitud": LON, "precision": 5, "metodo_lectura": "telepatia",
        }, content_type="application/json", **cab)
        self.assertEqual(malo.status_code, 400)

        r = self.client.post("/api/traspasos/confirmar", {
            "token": token, "latitud": LAT + A_50_METROS, "longitud": LON, "precision": 5,
            "metodo_lectura": "manual", "antiguedad_gps_seg": 1,
        }, content_type="application/json", **cab)
        self.assertEqual(r.status_code, 200, r.content)

        self.client.post(reverse("panel:login"), {"username": self.tesorero.nombre_usuario, "password": CLAVE})
        lista = self.client.get(reverse("panel:traspasos") + "?alertas=con")
        self.assertEqual(lista.status_code, 200)
        self.assertContains(lista, "Escrito a mano")
        detalle = self.client.get(reverse("panel:traspaso_detalle", args=[id_traspaso]))
        self.assertEqual(detalle.status_code, 200)
        self.assertContains(detalle, "mapa-traspaso")
        self.assertContains(detalle, "vendor/leaflet/leaflet.js")
        self.assertContains(detalle, "puntos-traspaso")
        self.assertEqual(self.client.get(reverse("panel:llavero_detalle", args=[self.l1.pk])).status_code, 200)
        self.assertEqual(self.client.get(reverse("panel:movimientos")).status_code, 200)

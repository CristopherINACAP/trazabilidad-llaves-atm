from django.urls import reverse
from rest_framework.test import APIClient

from core.models import Turno

from .base import CLAVE, LAT, LON, EscenarioBase


class ApiFlujoTests(EscenarioBase):
    def _cliente(self, usuario):
        c = APIClient()
        r = c.post("/api/auth/login", {"usuario": usuario.nombre_usuario, "password": CLAVE}, format="json")
        self.assertEqual(r.status_code, 200, r.content)
        c.credentials(HTTP_AUTHORIZATION=f"Token {r.json()['token']}")
        return c

    def test_login_no_distingue_mayusculas(self):
        r = APIClient().post("/api/auth/login", {"usuario": "VIG1", "password": CLAVE}, format="json")
        self.assertEqual(r.status_code, 200)
        self.assertEqual(r.json()["usuario"]["rol"], "vigilante")

    def test_login_invalido(self):
        r = APIClient().post("/api/auth/login", {"usuario": "vig1", "password": "mala"}, format="json")
        self.assertEqual(r.status_code, 401)
        self.assertEqual(r.json()["error"]["codigo"], "credenciales_invalidas")

    def test_sin_token(self):
        self.assertEqual(APIClient().get("/api/auth/me").status_code, 401)

    def test_flujo_completo_por_api(self):
        a, b = self._cliente(self.v1), self._cliente(self.v2)
        sup = a.get("/api/supervisores").json()
        self.assertEqual(sup[0]["id"], self.tesorero.pk)
        self.assertEqual(a.post("/api/turnos/iniciar", {"id_supervisor": self.tesorero.pk}, format="json").status_code, 201)
        self.assertEqual(b.post("/api/turnos/iniciar", {"id_supervisor": self.tesorero.pk}, format="json").status_code, 201)

        info = a.get("/api/llaveros/LLV-1").json()
        self.assertTrue(info["disponible"])
        self.assertEqual(a.post("/api/llaveros/retirar", {"codigo": "LLV-1"}, format="json").status_code, 201)
        r = b.post("/api/llaveros/retirar", {"codigo": "LLV-1"}, format="json")
        self.assertEqual(r.status_code, 409)
        self.assertEqual(r.json()["error"]["codigo"], "llavero_no_disponible")
        self.assertEqual(len(a.get("/api/llaveros/mios").json()), 1)

        receptores = a.get("/api/vigilantes/en-turno").json()
        self.assertEqual([v["id"] for v in receptores], [self.v2.pk])
        r = a.post("/api/traspasos", {"codigos": ["LLV-1"], "id_receptor": self.v2.pk,
                                      "latitud": LAT, "longitud": LON, "precision": 5}, format="json")
        self.assertEqual(r.status_code, 201, r.content)
        token = r.json()["token"]
        self.assertEqual(b.post("/api/traspasos/consultar", {"token": token}, format="json").json()["emisor"]["id"], self.v1.pk)
        id_tr = b.post("/api/traspasos/consultar", {"token": token}, format="json").json()["id"]
        self.assertEqual(a.get(f"/api/traspasos/{id_tr}").json()["estado"], "pendiente")
        r = b.post("/api/traspasos/confirmar", {"token": token, "latitud": LAT, "longitud": LON, "precision": 5}, format="json")
        self.assertEqual(r.status_code, 200, r.content)
        self.assertEqual(a.get(f"/api/traspasos/{id_tr}").json()["estado"], "confirmado")
        self.assertEqual(APIClient().get("/api/salud").json()["ok"], True)
        self.assertTrue(r.json()["aceptado"])
        r = b.post("/api/traspasos/confirmar", {"token": token, "latitud": LAT, "longitud": LON, "precision": 5}, format="json")
        self.assertEqual(r.json()["error"]["codigo"], "qr_utilizado")

        r = b.post("/api/llaveros/devolver", {"codigo": "LLV-1", "resultado": "conforme"}, format="json")
        self.assertEqual(r.status_code, 202)
        self.assertTrue(r.json()["custodia"]["devolucion_pendiente"])
        # Sin la recepción del tesorero, el turno no se puede cerrar.
        r = b.post("/api/turnos/finalizar")
        self.assertEqual(r.json()["error"]["codigo"], "devolucion_pendiente_aprobacion")
        from core.services import llaveros
        llaveros.recibir_devolucion(self.tesorero, r_id := b.get("/api/llaveros/mios").json()[0]["id"], "conforme")
        self.assertEqual(b.get("/api/llaveros/mios").json(), [])
        self.assertEqual(b.post("/api/turnos/finalizar").status_code, 200)
        self.assertGreaterEqual(len(b.get("/api/movimientos").json()), 2)

    def test_tesorero_no_opera_api_de_vigilante(self):
        c = self._cliente(self.tesorero)
        self.assertEqual(c.get("/api/auth/me").status_code, 200)
        self.assertEqual(c.post("/api/llaveros/retirar", {"codigo": "LLV-1"}, format="json").status_code, 403)

    def test_validacion_de_entrada(self):
        c = self._cliente(self.v1)
        r = c.post("/api/traspasos", {"codigos": []}, format="json")
        self.assertEqual(r.status_code, 400)
        self.assertIn("campos", r.json()["error"])


class WebTests(EscenarioBase):
    PAGINAS = ["dashboard", "llaveros", "custodia", "movimientos", "turnos", "vigilantes", "auditorias", "reportes"]

    def _login(self, usuario):
        return self.client.post(reverse("panel:login"), {"username": usuario.nombre_usuario, "password": CLAVE})

    def test_vigilante_no_ingresa_a_la_web(self):
        r = self._login(self.v1)
        self.assertEqual(r.status_code, 200)
        self.assertContains(r, "no tiene acceso")

    def test_paginas_cargan_para_tesorero_y_admin(self):
        from core.services import llaveros, traspasos, turnos
        turnos.iniciar_turno(self.v1, self.tesorero.pk)
        turnos.iniciar_turno(self.v2, self.tesorero.pk)
        llaveros.retirar(self.v1, "LLV-1")
        _, token = traspasos.crear(self.v1, ["LLV-1"], self.v2.pk, LAT, LON, 5)
        traspasos.confirmar(self.v2, token, LAT, LON, 5)
        for usuario in (self.tesorero, self.admin):
            self.client.logout()
            self.assertEqual(self._login(usuario).status_code, 302)
            for nombre in self.PAGINAS:
                r = self.client.get(reverse(f"panel:{nombre}"))
                self.assertEqual(r.status_code, 200, f"{nombre} ({usuario.rol})")
            self.assertEqual(self.client.get(reverse("panel:llavero_detalle", args=[self.l1.pk])).status_code, 200)
            turno = Turno.objects.first()
            self.assertEqual(self.client.get(reverse("panel:auditoria_nueva") + f"?turno={turno.pk}").status_code, 200)
            self.assertEqual(self.client.get(reverse("panel:movimientos") + "?tipo=RETIRO&desde=2020-01-01").status_code, 200)

    def test_sin_sesion_redirige_a_login(self):
        r = self.client.get(reverse("panel:dashboard"))
        self.assertEqual(r.status_code, 302)
        self.assertIn(reverse("panel:login"), r["Location"])

    def test_tesorero_crea_llavero_y_admin_no(self):
        self._login(self.tesorero)
        r = self.client.post(reverse("panel:llavero_nuevo"), {"codigo": "LLV-50", "descripcion": "Web"})
        self.assertEqual(r.status_code, 302)
        self.client.logout()
        self._login(self.admin)
        self.assertEqual(self.client.get(reverse("panel:llavero_nuevo")).status_code, 403)

    def test_tesorero_concilia_por_web(self):
        from core.services import llaveros, turnos
        turno = turnos.iniciar_turno(self.v1, self.tesorero.pk)
        llaveros.retirar(self.v1, "LLV-1")
        mov = self.devolver(self.v1, "LLV-1")
        turnos.finalizar_turno(self.v1)
        self._login(self.tesorero)
        url = reverse("panel:auditoria_nueva") + f"?turno={turno.pk}"
        r = self.client.post(url, {"resultado": "conciliado", "observacion": "", "verificados": [mov.pk]})
        self.assertEqual(r.status_code, 302)
        turno.refresh_from_db()
        self.assertEqual(turno.estado, "arqueado")


class ExportacionTests(EscenarioBase):
    def setUp(self):
        super().setUp()
        from core.services import llaveros, traspasos, turnos
        turnos.iniciar_turno(self.v1, self.tesorero.pk)
        turnos.iniciar_turno(self.v2, self.tesorero.pk)
        llaveros.retirar(self.v1, "LLV-1")
        llaveros.retirar(self.v1, "LLV-2")
        _, token = traspasos.crear(self.v1, ["LLV-1"], self.v2.pk, LAT, LON, 5)
        traspasos.confirmar(self.v2, token, LAT, LON, 5)
        self.devolver(self.v2, "LLV-1", "con_observacion", "Argolla suelta")
        self.client.post(reverse("panel:login"), {"username": self.tesorero.nombre_usuario, "password": CLAVE})

    def test_excel_tiene_hojas_resumen_y_detalle(self):
        from io import BytesIO
        from openpyxl import load_workbook
        r = self.client.get(reverse("panel:reporte_excel") + "?tipo=")
        self.assertEqual(r.status_code, 200)
        self.assertIn("spreadsheetml", r["Content-Type"])
        self.assertIn("attachment", r["Content-Disposition"])
        wb = load_workbook(BytesIO(r.content))
        self.assertEqual(wb.sheetnames, ["Resumen", "Movimientos", "Serie diaria"])
        detalle = wb["Movimientos"]
        tipos = {detalle.cell(row=f, column=7).value for f in range(6, detalle.max_row + 1)}
        self.assertEqual(tipos, {"Retiro", "Traspaso", "Devolución"})
        self.assertEqual(len(wb["Resumen"]._charts), 1)

    def test_excel_respeta_filtros(self):
        from io import BytesIO
        from openpyxl import load_workbook
        r = self.client.get(reverse("panel:reporte_excel") + "?tipo=traspaso")
        detalle = load_workbook(BytesIO(r.content))["Movimientos"]
        self.assertEqual({detalle.cell(row=f, column=7).value for f in range(6, detalle.max_row + 1)}, {"Traspaso"})

    def test_informe_imprimible(self):
        r = self.client.get(reverse("panel:reporte_imprimir"))
        self.assertEqual(r.status_code, 200)
        for texto in ("Informe de movimientos", "Resumen ejecutivo", "Actividad por vigilante", "Supervisor / Tesorero", "INF-"):
            self.assertContains(r, texto)

    def test_vigilante_no_exporta(self):
        self.client.logout()
        self.assertEqual(self.client.get(reverse("panel:reporte_excel")).status_code, 302)


class DevolucionesWebTests(EscenarioBase):
    def setUp(self):
        super().setUp()
        from core.services import llaveros, turnos
        turnos.iniciar_turno(self.v1, self.tesorero.pk)
        llaveros.retirar(self.v1, "LLV-1")
        self.custodia = llaveros.devolver(self.v1, "LLV-1")

    def _login(self, usuario):
        self.client.post(reverse("panel:login"), {"username": usuario.nombre_usuario, "password": CLAVE})

    def test_bandeja_y_recepcion_por_supervisor(self):
        self._login(self.tesorero)
        r = self.client.get(reverse("panel:devoluciones"))
        self.assertContains(r, "LLV-1")
        self.assertContains(r, "Recibido conforme")
        self.assertContains(self.client.get(reverse("panel:dashboard")), "esperando recepción en tesorería")
        r = self.client.post(reverse("panel:devoluciones"), {"id_custodia": self.custodia.pk, "decision": "conforme"}, follow=True)
        self.assertContains(r, "recibido en tesorería")
        self.assertContains(r, "No hay devoluciones esperando recepción")

    def test_administrador_solo_ve(self):
        self._login(self.admin)
        r = self.client.get(reverse("panel:devoluciones"))
        self.assertContains(r, "Solo un supervisor puede recibir devoluciones")
        r = self.client.post(reverse("panel:devoluciones"), {"id_custodia": self.custodia.pk, "decision": "conforme"}, follow=True)
        self.assertContains(r, "Solo un supervisor puede recibir devoluciones")
        from core.services import llaveros
        self.assertTrue(llaveros.custodia_activa(self.l1).devolucion_pendiente)


class ExtravioApiWebTests(EscenarioBase):
    def test_reporte_por_api_y_vista_en_panel(self):
        from core.services import llaveros, turnos
        turnos.iniciar_turno(self.v1, self.tesorero.pk)
        llaveros.retirar(self.v1, "LLV-1")
        api = APIClient()
        tk = api.post("/api/auth/login", {"usuario": "vig1", "password": CLAVE}, format="json").json()["token"]
        api.credentials(HTTP_AUTHORIZATION=f"Token {tk}")
        r = api.post("/api/llaveros/extravio", {"codigo": "LLV-1", "descripcion": "corto"}, format="json")
        self.assertEqual(r.json()["error"]["codigo"], "descripcion_requerida")
        r = api.post("/api/llaveros/extravio", {"codigo": "LLV-1", "descripcion": "Se perdió durante la ronda"}, format="json")
        self.assertEqual(r.status_code, 201)
        self.assertEqual(api.get("/api/llaveros/mios").json(), [])
        self.assertEqual(api.post("/api/turnos/finalizar").status_code, 200)
        self.client.post(reverse("panel:login"), {"username": self.tesorero.nombre_usuario, "password": CLAVE})
        self.assertContains(self.client.get(reverse("panel:llaveros")), "Extraviado")
        self.assertContains(self.client.get(reverse("panel:movimientos") + "?tipo=extravio"), "Extraviado")
        self.assertContains(self.client.get(reverse("panel:llavero_detalle", args=[self.l1.pk])), "Incidencia de pérdida abierta")

"""Etiquetas con código de barras (tesorero) y lectura con el lector Zebra en la huella del traspaso."""
import re

from barcode import Code128
from django.test import override_settings
from django.urls import reverse

from core.catalogos import EstadoTraspaso, MetodoLectura
from core.models import Auditoria
from core.services import etiquetas, huella, llaveros, traspasos, turnos
from core.services.errores import PermisoError, ReglaNegocioError

from .base import CLAVE, LAT, LON, EscenarioBase


def _decodificar(svg):
    """Reconstruye la secuencia de módulos desde el SVG y la compara con la codificación Code 128."""
    ancho = int(re.search(r'viewBox="0 0 (\d+) 40"', svg).group(1))
    modulos = ["0"] * ancho
    for x, w in re.findall(r'<rect x="(\d+)" y="0" width="(\d+)" height="40"/>', svg):
        for i in range(int(x), int(x) + int(w)):
            modulos[i] = "1"
    return "".join(modulos)


class EtiquetasTests(EscenarioBase):
    def test_el_svg_codifica_exactamente_el_codigo_del_llavero_con_margenes(self):
        svg = etiquetas.svg_code128("ATM-CEN-001")
        esperado = Code128("ATM-CEN-001").build()[0]
        margen = "0" * etiquetas.MARGEN_MODULOS
        self.assertEqual(_decodificar(svg), margen + esperado + margen)
        self.assertNotIn("Plaza", svg)                          # sin datos del ATM

    def test_hojas_respetan_formato_inicio_y_copias(self):
        ls = [self.l1, self.l2]
        f, hojas = etiquetas.preparar_hojas(ls, "a4_24", inicio=23, copias=2)
        self.assertEqual(len(hojas), 2)                         # 22 vacías + 4 etiquetas → 2 hojas
        self.assertIsNone(hojas[0][21])
        self.assertEqual([e["codigo"] for e in hojas[0][22:]], ["LLV-1", "LLV-1"])
        self.assertEqual([e["codigo"] for e in hojas[1] if e], ["LLV-2", "LLV-2"])
        f, hojas = etiquetas.preparar_hojas(ls, "rollo_50x25")
        self.assertEqual(sum(1 for h in hojas for e in h if e), 2)

    def test_registro_en_bitacora_y_permisos(self):
        etiquetas.registrar_impresion(self.tesorero, [self.l1], "a4_24", 1)
        self.assertTrue(Auditoria.objects.filter(detalle="IMPRIMIR_ETIQUETAS").exists())
        with self.assertRaises(PermisoError):
            etiquetas.registrar_impresion(self.admin, [self.l1], "a4_24", 1)

    def test_codigo_con_historial_no_se_puede_cambiar(self):
        nuevo = llaveros.guardar_llavero(self.tesorero, {"codigo": "LLV-NUEVO"})
        llaveros.guardar_llavero(self.tesorero, {"codigo": "LLV-NUEVO-2"}, nuevo)      # sin historial: sí
        turnos.iniciar_turno(self.v1, self.tesorero.pk)
        llaveros.retirar(self.v1, "LLV-1")
        with self.assertRaises(ReglaNegocioError) as e:
            llaveros.guardar_llavero(self.tesorero, {"codigo": "OTRO", "descripcion": "x"}, self.l1)
        self.assertEqual(e.exception.codigo, "codigo_con_historial")
        llaveros.guardar_llavero(self.tesorero, {"codigo": "LLV-1", "descripcion": "Nueva descripción"}, self.l1)

    def test_panel_vista_previa_e_impresion(self):
        self.client.post(reverse("panel:login"), {"username": self.tesorero.nombre_usuario, "password": CLAVE})
        url = reverse("panel:llavero_etiquetas")
        self.assertContains(self.client.get(reverse("panel:llaveros")), url)
        previa = self.client.get(url, {"ids": [self.l1.pk, self.l2.pk], "formato": "a4_65"})
        self.assertContains(previa, "Vista previa")
        self.assertContains(previa, "LLV-2")
        self.assertFalse(Auditoria.objects.filter(detalle="IMPRIMIR_ETIQUETAS").exists())   # la vista previa no registra
        impresion = self.client.post(url, {"lista": f"{self.l1.pk},{self.l2.pk}", "formato": "a4_24", "copias": "1"})
        self.assertContains(impresion, "window.print")
        self.assertContains(impresion, "<svg")
        self.assertNotContains(impresion, "ATM Plaza")                                     # descripción fuera de la etiqueta
        self.assertTrue(Auditoria.objects.filter(detalle="IMPRIMIR_ETIQUETAS").exists())
        todos = self.client.get(url, {"todos": "1"})
        self.assertContains(todos, "LLV-3")
        self.assertRedirects(self.client.get(url), reverse("panel:llaveros"), fetch_redirect_response=False)
        detalle = self.client.get(reverse("panel:llavero_detalle", args=[self.l1.pk]) + "?nuevo=1")
        self.assertContains(detalle, "Imprima su etiqueta")

    def test_admin_no_imprime_etiquetas(self):
        self.client.post(reverse("panel:login"), {"username": self.admin.nombre_usuario, "password": CLAVE})
        self.assertEqual(self.client.get(reverse("panel:llavero_etiquetas"), {"ids": [self.l1.pk]}).status_code, 403)


class LectorZebraTests(EscenarioBase):
    def setUp(self):
        super().setUp()
        turnos.iniciar_turno(self.v1, self.tesorero.pk)
        turnos.iniciar_turno(self.v2, self.tesorero.pk)
        llaveros.retirar(self.v1, "LLV-1")

    @override_settings(TRASPASO_PERMITIR_CODIGO_MANUAL=False)
    def test_lector_cuenta_como_lectura_fisica_sin_alerta(self):
        t, token = traspasos.crear(self.v1, ["LLV-1"], self.v2.pk, LAT, LON, 8)
        r = traspasos.confirmar(self.v2, token, LAT + 0.0003, LON, 6, metodo_lectura=MetodoLectura.LECTOR)
        self.assertTrue(r.aceptado)
        t.refresh_from_db()
        self.assertEqual(t.estado, EstadoTraspaso.CONFIRMADO)
        h = huella.calcular(t)
        self.assertEqual(h.metodo_lectura, "lector")
        self.assertFalse(any("lector" in a.texto.lower() for a in h.alertas))

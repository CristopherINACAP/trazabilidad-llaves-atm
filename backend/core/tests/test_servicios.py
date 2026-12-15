from datetime import timedelta
from unittest import mock

from django.db import IntegrityError, transaction
from django.test import override_settings
from django.utils import timezone

from core.catalogos import (EstadoLlavero, EstadoTraspaso, EstadoTurno, Incidencia as Inc,
                            ResultadoDevolucion, TipoMovimiento)
from core.models import Auditoria, Custodia, Incidencia, Llavero, Movimiento, TurnoLlavero
from core.services import arqueos, consultas, llaveros, traspasos, turnos
from core.services.errores import NoEncontradoError, PermisoError, ReglaNegocioError

from .base import A_50_METROS, A_500_METROS, LAT, LON, EscenarioBase


class TurnoTests(EscenarioBase):
    def test_iniciar_y_no_duplicar_turno(self):
        t = turnos.iniciar_turno(self.v1, self.tesorero.pk, "ab1234")
        self.assertEqual(t.estado, EstadoTurno.EN_CURSO)
        self.assertEqual(t.placa, "AB1234")
        with self.assertRaises(ReglaNegocioError) as ctx:
            turnos.iniciar_turno(self.v1, self.tesorero.pk)
        self.assertEqual(ctx.exception.codigo, "turno_ya_activo")

    def test_no_inicia_nuevo_turno_hasta_el_arqueo(self):
        turnos.iniciar_turno(self.v1, self.tesorero.pk)
        t = turnos.finalizar_turno(self.v1)
        self.assertEqual(t.estado, EstadoTurno.ENTREGADO)
        with self.assertRaises(ReglaNegocioError) as ctx:
            turnos.iniciar_turno(self.v1, self.tesorero.pk)
        self.assertEqual(ctx.exception.codigo, "turno_pendiente_arqueo")
        arqueos.registrar(self.tesorero, t.pk, [], "")
        self.assertEqual(turnos.iniciar_turno(self.v1, self.tesorero.pk).estado, EstadoTurno.EN_CURSO)

    def test_supervisor_debe_tener_rol_supervisor(self):
        with self.assertRaises(NoEncontradoError):
            turnos.iniciar_turno(self.v1, self.v2.pk)
        with self.assertRaises(NoEncontradoError):
            turnos.iniciar_turno(self.v1, self.admin.pk)

    def test_solo_vigilante_inicia_turno(self):
        with self.assertRaises(PermisoError):
            turnos.iniciar_turno(self.tesorero, self.tesorero.pk)

    def test_no_finaliza_con_llaveros_en_custodia(self):
        turnos.iniciar_turno(self.v1, self.tesorero.pk)
        llaveros.retirar(self.v1, "LLV-1")
        with self.assertRaises(ReglaNegocioError) as ctx:
            turnos.finalizar_turno(self.v1)
        self.assertEqual(ctx.exception.codigo, "turno_con_custodia")
        self.devolver(self.v1, "LLV-1")
        t = turnos.finalizar_turno(self.v1)
        self.assertEqual(t.estado, EstadoTurno.ENTREGADO)
        self.assertIsNotNone(t.fecha_entrega)


class RetiroDevolucionTests(EscenarioBase):
    def setUp(self):
        super().setUp()
        self.t1 = turnos.iniciar_turno(self.v1, self.tesorero.pk)
        self.t2 = turnos.iniciar_turno(self.v2, self.tesorero.pk)

    def test_retiro_registra_custodia_movimiento_del_trigger_y_estado(self):
        custodia, mov = llaveros.retirar(self.v1, "LLV-1")
        self.assertEqual(custodia.usuario, self.v1)
        self.assertEqual(custodia.turno, self.t1)
        # El movimiento lo creó el trigger (no la aplicación): actor NULL, responsable = vigilante.
        self.assertIsNotNone(mov)
        self.assertEqual(mov.tipo, TipoMovimiento.INICIO_CUSTODIA)
        self.assertIsNone(mov.usuario_actor)
        self.assertEqual(mov.usuario_responsable, self.v1)
        self.assertEqual(mov.turno, self.t1)
        self.assertEqual(Movimiento.objects.filter(llavero=self.l1).count(), 1)
        self.assertEqual(Llavero.objects.get(codigo="LLV-1").estado, EstadoLlavero.ASIGNADO)
        self.assertTrue(TurnoLlavero.objects.filter(turno=self.t1, llavero=self.l1, devuelto_arqueo=False).exists())
        self.assertTrue(Auditoria.objects.filter(detalle="RETIRO", usuario_actor=self.v1, origen="api").exists())

    def test_retirar_dos_veces_el_mismo_llavero_en_un_turno(self):
        llaveros.retirar(self.v1, "LLV-1")
        self.devolver(self.v1, "LLV-1")
        llaveros.retirar(self.v1, "LLV-1")  # turno_llavero_unico no debe fallar
        self.assertEqual(TurnoLlavero.objects.filter(turno=self.t1, llavero=self.l1).count(), 1)

    def test_doble_retiro_rechazado(self):
        llaveros.retirar(self.v1, "LLV-1")
        with self.assertRaises(ReglaNegocioError) as ctx:
            llaveros.retirar(self.v2, "LLV-1")
        self.assertEqual(ctx.exception.codigo, "llavero_no_disponible")
        with self.assertRaises(ReglaNegocioError):
            llaveros.retirar(self.v1, "LLV-1")
        self.assertEqual(Custodia.objects.filter(llavero=self.l1, fecha_fin__isnull=True).count(), 1)

    def test_bd_impide_dos_custodias_activas(self):
        llaveros.retirar(self.v1, "LLV-1")
        with self.assertRaises(IntegrityError), transaction.atomic():
            Custodia.objects.create(llavero=self.l1, usuario=self.v2, turno=self.t2, fecha_inicio=timezone.now())

    def test_retiro_sin_turno_u_observado_o_inexistente(self):
        with self.assertRaises(ReglaNegocioError) as ctx:
            llaveros.retirar(self.v3, "LLV-1")
        self.assertEqual(ctx.exception.codigo, "sin_turno_activo")
        with self.assertRaises(ReglaNegocioError) as ctx:
            llaveros.retirar(self.v1, "LLV-3")
        self.assertEqual(ctx.exception.codigo, "llavero_observado")
        with self.assertRaises(NoEncontradoError):
            llaveros.retirar(self.v1, "NO-EXISTE")

    def test_devolucion_y_no_duplicada(self):
        llaveros.retirar(self.v1, "LLV-1")
        mov = self.devolver(self.v1, "LLV-1", ResultadoDevolucion.CON_OBSERVACION, "Argolla dañada")
        self.assertEqual(mov.tipo, TipoMovimiento.DEVOLUCION)
        self.assertEqual(mov.resultado, ResultadoDevolucion.CON_OBSERVACION)
        self.assertIn("Argolla dañada", mov.descripcion)
        self.assertIsNone(llaveros.custodia_activa(self.l1))
        self.assertEqual(Llavero.objects.get(codigo="LLV-1").estado, EstadoLlavero.DISPONIBLE)
        with self.assertRaises(ReglaNegocioError) as ctx:
            self.devolver(self.v1, "LLV-1")
        self.assertEqual(ctx.exception.codigo, "llavero_no_en_su_custodia")
        self.assertEqual(Custodia.objects.filter(llavero=self.l1).count(), 1)  # historial conservado

    def test_no_devuelve_llavero_ajeno(self):
        llaveros.retirar(self.v1, "LLV-1")
        with self.assertRaises(ReglaNegocioError):
            self.devolver(self.v2, "LLV-1")

    def test_observacion_obligatoria_si_hay_observacion(self):
        llaveros.retirar(self.v1, "LLV-1")
        with self.assertRaises(ReglaNegocioError):
            self.devolver(self.v1, "LLV-1", ResultadoDevolucion.CON_OBSERVACION, "")


class TraspasoTests(EscenarioBase):
    def setUp(self):
        super().setUp()
        self.t1 = turnos.iniciar_turno(self.v1, self.tesorero.pk)
        self.t2 = turnos.iniciar_turno(self.v2, self.tesorero.pk)
        llaveros.retirar(self.v1, "LLV-1")
        llaveros.retirar(self.v1, "LLV-2")

    def _crear(self, codigos=("LLV-1",), receptor=None):
        return traspasos.crear(self.v1, list(codigos), (receptor or self.v2).pk, LAT, LON, 10)

    def test_traspaso_exitoso_cambia_custodia_y_conserva_historial(self):
        traspaso, token = self._crear(["LLV-1", "LLV-2"])
        self.assertEqual(traspaso.estado, EstadoTraspaso.PENDIENTE)
        r = traspasos.confirmar(self.v2, token, LAT + A_50_METROS, LON, 8)
        self.assertTrue(r.aceptado)
        self.assertAlmostEqual(r.distancia, 50, delta=3)

        traspaso.refresh_from_db()
        self.assertEqual(traspaso.estado, EstadoTraspaso.CONFIRMADO)
        self.assertIsNotNone(traspaso.fecha_confirmacion)
        self.assertAlmostEqual(float(traspaso.distancia_metros), 50, delta=3)
        self.assertEqual(set(traspaso.ubicaciones.values_list("tipo_registro", flat=True)), {"solicitud", "confirmacion"})

        for llavero in (self.l1, self.l2):
            activa = Custodia.objects.get(llavero=llavero, fecha_fin__isnull=True)
            self.assertEqual(activa.usuario, self.v2)
            self.assertEqual(activa.turno, self.t2)
            self.assertEqual(Custodia.objects.filter(llavero=llavero).count(), 2)  # historial intacto
            self.assertEqual(Movimiento.objects.filter(llavero=llavero, traspaso=traspaso, tipo=TipoMovimiento.TRASPASO).count(), 1)
            # El inicio_custodia del receptor (trigger) no se cuenta como retiro.
            self.assertEqual(consultas.movimientos(id_llavero=llavero.pk, tipo="retiro").count(), 1)
        self.assertEqual(consultas.resumen_movimientos(consultas.movimientos())["retiros"], 2)

    def test_qr_no_reutilizable(self):
        _, token = self._crear()
        traspasos.confirmar(self.v2, token, LAT, LON, 5)
        with self.assertRaises(ReglaNegocioError) as ctx:
            traspasos.confirmar(self.v2, token, LAT, LON, 5)
        self.assertEqual(ctx.exception.codigo, "qr_utilizado")

    def test_qr_de_otro_receptor_y_qr_manipulado(self):
        turnos.iniciar_turno(self.v3, self.tesorero.pk)
        _, token = self._crear()
        with self.assertRaises(PermisoError):
            traspasos.confirmar(self.v3, token, LAT, LON, 5)
        with self.assertRaises(ReglaNegocioError) as ctx:
            traspasos.confirmar(self.v2, token[:-2] + "xx", LAT, LON, 5)
        self.assertEqual(ctx.exception.codigo, "qr_invalido")

    def test_fuera_de_geocerca_queda_rechazado_sin_cambiar_custodia(self):
        traspaso, token = self._crear()
        r = traspasos.confirmar(self.v2, token, LAT + A_500_METROS, LON, 5)
        self.assertFalse(r.aceptado)
        traspaso.refresh_from_db()
        self.assertEqual(traspaso.estado, EstadoTraspaso.RECHAZADO)
        self.assertIsNone(traspaso.fecha_confirmacion)
        self.assertGreater(traspaso.distancia_metros, 100)
        self.assertEqual(Custodia.objects.get(llavero=self.l1, fecha_fin__isnull=True).usuario, self.v1)
        self.assertFalse(Movimiento.objects.filter(traspaso=traspaso).exists())

    @override_settings(GEOCERCA_RADIO_METROS=1000)
    def test_radio_configurable(self):
        _, token = self._crear()
        self.assertTrue(traspasos.confirmar(self.v2, token, LAT + A_500_METROS, LON, 5).aceptado)

    def test_qr_expirado_queda_cancelado(self):
        traspaso, token = self._crear()
        futuro = timezone.now() + timedelta(seconds=10_000)
        with mock.patch("django.utils.timezone.now", return_value=futuro):
            with self.assertRaises(ReglaNegocioError) as ctx:
                traspasos.confirmar(self.v2, token, LAT, LON, 5)
            self.assertEqual(ctx.exception.codigo, "qr_expirado")
            traspasos.expirar_vencidos()
        traspaso.refresh_from_db()
        self.assertEqual(traspaso.estado, EstadoTraspaso.CANCELADO)
        self.assertEqual(traspaso.observacion, traspasos.OBSERVACION_EXPIRADO)
        with self.assertRaises(ReglaNegocioError) as ctx:
            traspasos.confirmar(self.v2, token, LAT, LON, 5)
        self.assertEqual(ctx.exception.codigo, "qr_expirado")
        self.assertEqual(Custodia.objects.get(llavero=self.l1, fecha_fin__isnull=True).usuario, self.v1)

    def test_precision_insuficiente_no_consume_qr(self):
        _, token = self._crear()
        with self.assertRaises(ReglaNegocioError) as ctx:
            traspasos.confirmar(self.v2, token, LAT, LON, 500)
        self.assertEqual(ctx.exception.codigo, "ubicacion_insuficiente")
        self.assertTrue(traspasos.confirmar(self.v2, token, LAT, LON, 5).aceptado)

    def test_no_duplica_traspaso_pendiente_ni_devuelve_en_traspaso(self):
        self._crear()
        with self.assertRaises(ReglaNegocioError) as ctx:
            self._crear()
        self.assertEqual(ctx.exception.codigo, "traspaso_pendiente")
        with self.assertRaises(ReglaNegocioError):
            self.devolver(self.v1, "LLV-1")

    def test_cancelar_libera_el_llavero(self):
        traspaso, token = self._crear()
        traspasos.cancelar(self.v1, traspaso.pk)
        with self.assertRaises(ReglaNegocioError):
            traspasos.confirmar(self.v2, token, LAT, LON, 5)
        self.devolver(self.v1, "LLV-1")

    def test_receptor_debe_tener_turno_y_no_ser_el_emisor(self):
        with self.assertRaises(ReglaNegocioError):
            self._crear(receptor=self.v3)
        with self.assertRaises(ReglaNegocioError):
            self._crear(receptor=self.v1)

    def test_no_traspasa_llavero_ajeno(self):
        with self.assertRaises(ReglaNegocioError):
            traspasos.crear(self.v2, ["LLV-1"], self.v1.pk, LAT, LON, 5)

    def test_error_de_la_funcion_bd_se_informa(self):
        _, token = self._crear()
        # Inconsistencia simulada: la custodia del emisor se cerró por fuera.
        Custodia.objects.filter(llavero=self.l1, fecha_fin__isnull=True).update(fecha_fin=timezone.now())
        with self.assertRaises(ReglaNegocioError) as ctx:
            traspasos.confirmar(self.v2, token, LAT, LON, 5)
        self.assertEqual(ctx.exception.codigo, "traspaso_rechazado_bd")
        self.assertIn("no tiene todas las custodias", ctx.exception.mensaje)


class CadenaCustodiaYArqueoTests(EscenarioBase):
    """Recorre el ciclo completo y responde las preguntas A–I de la auditoría."""

    def test_ciclo_completo(self):
        t1 = turnos.iniciar_turno(self.v1, self.tesorero.pk)
        t2 = turnos.iniciar_turno(self.v2, self.tesorero.pk)
        llaveros.retirar(self.v1, "LLV-1")
        llaveros.retirar(self.v1, "LLV-2")
        _, token = traspasos.crear(self.v1, ["LLV-1"], self.v2.pk, LAT, LON, 5)
        traspasos.confirmar(self.v2, token, LAT, LON, 5)
        self.devolver(self.v2, "LLV-1")

        h = consultas.historial_llavero(self.l1)
        movs = h["movimientos"]
        self.assertEqual([m.tipo for m in movs],
                         [TipoMovimiento.INICIO_CUSTODIA, TipoMovimiento.TRASPASO, TipoMovimiento.DEVOLUCION])
        retiro, traspaso_mov, devolucion = movs
        traspaso = h["traspasos"][0]
        self.assertIsNone(llaveros.custodia_activa(self.l1))                    # A (devuelto)
        self.assertEqual(retiro.destino, self.v1)                               # B
        self.assertIsNotNone(retiro.fecha_movimiento)                           # C
        self.assertEqual(traspaso_mov.destino, self.v2)                         # D
        self.assertEqual(traspaso_mov.origen, self.v1)                          # E
        self.assertIsNotNone(traspaso.fecha_confirmacion)                       # F
        self.assertEqual(devolucion.origen, self.v2)                            # G
        self.assertIsNotNone(devolucion.fecha_movimiento)                       # H
        pendientes = {c.llavero.codigo for c in consultas.custodias_activas()}  # I
        self.assertEqual(pendientes, {"LLV-2"})
        self.assertEqual(llaveros.custodia_activa(self.l2).usuario, self.v1)   # A (en custodia)

        # Arqueo del turno 1: retiró 2, entregó 1 por traspaso, devolvió 1.
        self.devolver(self.v1, "LLV-2")
        turnos.finalizar_turno(self.v1)
        r = arqueos.resumen_turno(t1)
        self.assertEqual((len(r["retirados"]), len(r["recibidos"]), len(r["entregados"]), len(r["devueltos"])), (2, 0, 1, 1))
        self.assertTrue(r["consistente"])
        turno, diferencias, incidencia = arqueos.registrar(self.tesorero, t1.pk, [r["devueltos"][0].pk], "")
        self.assertEqual(turno.estado, EstadoTurno.ARQUEADO)
        self.assertEqual(diferencias, [])
        self.assertIsNone(incidencia)
        self.assertTrue(TurnoLlavero.objects.get(turno=t1, llavero=self.l2).devuelto_arqueo)
        with self.assertRaises(ReglaNegocioError):
            arqueos.registrar(self.tesorero, t1.pk, [], "otra vez")

        # Turno 2: recibió 1 y devolvió 1; el supervisor NO lo encuentra físicamente -> diferencia.
        turnos.finalizar_turno(self.v2)
        r2 = arqueos.resumen_turno(t2)
        self.assertEqual((len(r2["retirados"]), len(r2["recibidos"]), len(r2["devueltos"])), (0, 1, 1))
        self.assertTrue(r2["consistente"])
        with self.assertRaises(ReglaNegocioError):
            arqueos.registrar(self.tesorero, t2.pk, [], "")  # observación obligatoria
        turno, diferencias, incidencia = arqueos.registrar(self.tesorero, t2.pk, [], "No llegó a tesorería")
        self.assertEqual(turno.estado, EstadoTurno.ARQUEADO)
        self.assertEqual(len(diferencias), 1)
        self.assertEqual((incidencia.estado, incidencia.tipo), (Inc.ABIERTA, Inc.TIPO_PERDIDA))
        self.assertEqual(consultas.indicadores_dashboard()["diferencias_pendientes"], 1)
        arqueos.resolver_incidencia(self.tesorero, incidencia.pk, "Ubicado en bóveda")
        resuelta = Incidencia.objects.get(pk=incidencia.pk)
        self.assertEqual(resuelta.estado, Inc.RESUELTA)
        self.assertIsNotNone(resuelta.fecha_resolucion)

    def test_diferencia_informada_manualmente(self):
        t1 = turnos.iniciar_turno(self.v1, self.tesorero.pk)
        turnos.finalizar_turno(self.v1)
        _, diferencias, incidencia = arqueos.registrar(self.tesorero, t1.pk, [], "Faltó firma", con_diferencias=True)
        self.assertEqual(len(diferencias), 1)
        self.assertEqual(incidencia.tipo, Inc.TIPO_OTRO)

    def test_solo_supervisor_arquea_y_solo_turnos_entregados(self):
        t1 = turnos.iniciar_turno(self.v1, self.tesorero.pk)
        with self.assertRaises(ReglaNegocioError):
            arqueos.registrar(self.tesorero, t1.pk, [], "")
        turnos.finalizar_turno(self.v1)
        with self.assertRaises(PermisoError):
            arqueos.registrar(self.admin, t1.pk, [], "")


class CatalogoLlaverosTests(EscenarioBase):
    """El catálogo de llaveros es operativo: lo administra el tesorero (no el administrador)."""

    def test_crear_editar_y_desactivar(self):
        l = llaveros.guardar_llavero(self.tesorero, {"codigo": "LLV-9", "descripcion": "Nuevo"})
        self.assertEqual(l.estado, EstadoLlavero.DISPONIBLE)
        with self.assertRaises(ReglaNegocioError):
            llaveros.guardar_llavero(self.tesorero, {"codigo": "LLV-1"})
        llaveros.cambiar_activo(self.tesorero, l, False)
        self.assertEqual(Llavero.objects.get(pk=l.pk).estado, EstadoLlavero.OBSERVADO)
        llaveros.cambiar_activo(self.tesorero, l, True)
        self.assertEqual(Llavero.objects.get(pk=l.pk).estado, EstadoLlavero.DISPONIBLE)
        with self.assertRaises(PermisoError):
            llaveros.guardar_llavero(self.admin, {"codigo": "X"})

    def test_no_desactiva_llavero_en_custodia(self):
        turnos.iniciar_turno(self.v1, self.tesorero.pk)
        llaveros.retirar(self.v1, "LLV-1")
        with self.assertRaises(ReglaNegocioError):
            llaveros.cambiar_activo(self.tesorero, self.l1, False)

    def test_eliminar_solo_llaveros_sin_historial(self):
        nuevo = llaveros.guardar_llavero(self.tesorero, {"codigo": "LLV-NUEVO"})
        self.assertEqual(llaveros.eliminar_llavero(self.tesorero, nuevo), "LLV-NUEVO")
        self.assertFalse(Llavero.objects.filter(codigo="LLV-NUEVO").exists())
        turnos.iniciar_turno(self.v1, self.tesorero.pk)
        llaveros.retirar(self.v1, "LLV-1")
        with self.assertRaises(ReglaNegocioError):      # en custodia
            llaveros.eliminar_llavero(self.tesorero, self.l1)
        self.devolver(self.v1, "LLV-1")
        with self.assertRaises(ReglaNegocioError) as e:  # con historial
            llaveros.eliminar_llavero(self.tesorero, self.l1)
        self.assertEqual(e.exception.codigo, "llavero_con_historial")
        self.assertTrue(Llavero.objects.filter(pk=self.l1.pk).exists())
        with self.assertRaises(PermisoError):
            llaveros.eliminar_llavero(self.admin, self.l2)


class DevolucionConAprobacionTests(EscenarioBase):
    """La devolución queda pendiente hasta que un tesorero la recibe en la web."""

    def setUp(self):
        super().setUp()
        self.t1 = turnos.iniciar_turno(self.v1, self.tesorero.pk)
        llaveros.retirar(self.v1, "LLV-1")

    def test_solicitud_no_cierra_la_custodia_y_bloquea_el_cierre_de_turno(self):
        c = llaveros.devolver(self.v1, "LLV-1")
        self.assertTrue(c.devolucion_pendiente)
        self.assertEqual(llaveros.custodia_activa(self.l1).usuario, self.v1)       # sigue a su nombre
        self.assertFalse(Movimiento.objects.filter(tipo=TipoMovimiento.DEVOLUCION).exists())
        with self.assertRaises(ReglaNegocioError) as ctx:
            turnos.finalizar_turno(self.v1)
        self.assertEqual(ctx.exception.codigo, "devolucion_pendiente_aprobacion")
        with self.assertRaises(ReglaNegocioError) as ctx:
            llaveros.devolver(self.v1, "LLV-1")
        self.assertEqual(ctx.exception.codigo, "devolucion_ya_solicitada")
        self.assertEqual(list(consultas.devoluciones_por_recibir()), [c])

    def test_no_se_puede_traspasar_con_devolucion_pendiente(self):
        turnos.iniciar_turno(self.v2, self.tesorero.pk)
        llaveros.devolver(self.v1, "LLV-1")
        with self.assertRaises(ReglaNegocioError) as ctx:
            traspasos.crear(self.v1, ["LLV-1"], self.v2.pk, LAT, LON, 5)
        self.assertEqual(ctx.exception.codigo, "devolucion_pendiente")

    def test_recepcion_conforme_cierra_custodia(self):
        c = llaveros.devolver(self.v1, "LLV-1")
        _, mov, inc = llaveros.recibir_devolucion(self.tesorero, c.pk, "conforme")
        self.assertIsNone(inc)
        self.assertIsNone(llaveros.custodia_activa(self.l1))
        self.assertEqual(Llavero.objects.get(pk=self.l1.pk).estado, EstadoLlavero.DISPONIBLE)
        self.assertEqual((mov.tipo, mov.usuario_actor, mov.usuario_responsable), (TipoMovimiento.DEVOLUCION, self.v1, self.tesorero))
        self.assertEqual(turnos.finalizar_turno(self.v1).estado, EstadoTurno.ENTREGADO)
        with self.assertRaises(ReglaNegocioError) as ctx:  # no se procesa dos veces
            llaveros.recibir_devolucion(self.tesorero, c.pk, "conforme")
        self.assertEqual(ctx.exception.codigo, "devolucion_no_pendiente")

    def test_recepcion_con_dano_abre_incidencia_y_deja_llavero_observado(self):
        c = llaveros.devolver(self.v1, "LLV-1")
        with self.assertRaises(ReglaNegocioError):
            llaveros.recibir_devolucion(self.tesorero, c.pk, "danado", "")  # observación obligatoria
        _, mov, inc = llaveros.recibir_devolucion(self.tesorero, c.pk, "danado", "Argolla cortada")
        self.assertEqual((inc.tipo, inc.estado, inc.llavero_id), (Inc.TIPO_DANO, Inc.ABIERTA, self.l1.pk))
        self.assertEqual(mov.resultado, ResultadoDevolucion.CON_OBSERVACION)
        self.assertIsNone(llaveros.custodia_activa(self.l1))
        self.assertEqual(Llavero.objects.get(pk=self.l1.pk).estado, EstadoLlavero.OBSERVADO)
        with self.assertRaises(ReglaNegocioError):  # no se puede volver a retirar
            llaveros.retirar(self.v1, "LLV-1")

    def test_no_llego_mantiene_el_llavero_con_el_vigilante(self):
        c = llaveros.devolver(self.v1, "LLV-1")
        _, mov, inc = llaveros.recibir_devolucion(self.tesorero, c.pk, "no_llego")
        self.assertIsNone(mov)
        self.assertIsNone(inc)
        activa = llaveros.custodia_activa(self.l1)
        self.assertEqual(activa.usuario, self.v1)
        self.assertFalse(activa.devolucion_pendiente)
        with self.assertRaises(ReglaNegocioError) as ctx:
            turnos.finalizar_turno(self.v1)
        self.assertEqual(ctx.exception.codigo, "turno_con_custodia")
        self.assertTrue(llaveros.devolver(self.v1, "LLV-1").devolucion_pendiente)  # puede volver a solicitar

    def test_vigilante_puede_cancelar_su_solicitud(self):
        llaveros.devolver(self.v1, "LLV-1")
        self.assertFalse(llaveros.cancelar_devolucion(self.v1, "LLV-1").devolucion_pendiente)
        self.assertEqual(list(consultas.devoluciones_por_recibir()), [])

    def test_solo_un_supervisor_recibe(self):
        c = llaveros.devolver(self.v1, "LLV-1")
        for usuario in (self.admin, self.v2):
            with self.assertRaises(PermisoError):
                llaveros.recibir_devolucion(usuario, c.pk, "conforme")


class ExtravioTests(EscenarioBase):
    """El vigilante reporta un llavero perdido: se cierra la custodia y se abre una incidencia."""

    def setUp(self):
        super().setUp()
        self.t1 = turnos.iniciar_turno(self.v1, self.tesorero.pk)
        llaveros.retirar(self.v1, "LLV-1")
        llaveros.retirar(self.v1, "LLV-2")

    def test_extravio_permite_cerrar_turno_y_deja_registro(self):
        inc = llaveros.reportar_extravio(self.v1, "LLV-1", "Se cayó del vehículo en Av. Providencia")
        self.assertEqual((inc.tipo, inc.prioridad, inc.estado), (Inc.TIPO_PERDIDA, "critica", Inc.ABIERTA))
        self.assertIsNone(llaveros.custodia_activa(self.l1))
        self.assertEqual(Llavero.objects.get(pk=self.l1.pk).estado, EstadoLlavero.OBSERVADO)
        mov = Movimiento.objects.get(llavero=self.l1, tipo=TipoMovimiento.EXTRAVIO)
        self.assertEqual(mov.usuario_actor, self.v1)
        self.assertTrue(Auditoria.objects.filter(detalle="REPORTAR_EXTRAVIO", usuario_actor=self.v1).exists())
        self.assertIn(self.l1.pk, consultas.llaveros_extraviados())
        m = consultas.anotar_origen_destino(list(consultas.movimientos(tipo="extravio")))[0]
        self.assertEqual((m.origen, m.destino, m.extraviado), (self.v1, None, True))
        with self.assertRaises(ReglaNegocioError):  # nadie puede retirarlo
            llaveros.retirar(self.v1, "LLV-1")
        self.devolver(self.v1, "LLV-2")
        self.assertEqual(turnos.finalizar_turno(self.v1).estado, EstadoTurno.ENTREGADO)

    def test_arqueo_cuadra_y_menciona_el_extravio(self):
        llaveros.reportar_extravio(self.v1, "LLV-1", "Extraviado durante la ronda nocturna")
        self.devolver(self.v1, "LLV-2")
        turnos.finalizar_turno(self.v1)
        r = arqueos.resumen_turno(self.t1)
        self.assertEqual((len(r["retirados"]), len(r["devueltos"]), len(r["extraviados"])), (2, 1, 1))
        self.assertTrue(r["consistente"])
        turno, diferencias, incidencia = arqueos.registrar(self.tesorero, self.t1.pk, [r["devueltos"][0].pk], "")
        self.assertEqual(diferencias, [])          # no duplica la incidencia de pérdida
        self.assertIsNone(incidencia)
        self.assertIn("extraviado", turno.reporte_final)
        self.assertTrue(consultas.turnos(id_turno=self.t1.pk).get().con_diferencias)

    def test_validaciones(self):
        with self.assertRaises(ReglaNegocioError) as ctx:
            llaveros.reportar_extravio(self.v1, "LLV-1", "corto")
        self.assertEqual(ctx.exception.codigo, "descripcion_requerida")
        turnos.iniciar_turno(self.v2, self.tesorero.pk)
        with self.assertRaises(ReglaNegocioError):  # no es suyo
            llaveros.reportar_extravio(self.v2, "LLV-1", "No lo encuentro en ningún lado")
        traspasos.crear(self.v1, ["LLV-1"], self.v2.pk, LAT, LON, 5)
        with self.assertRaises(ReglaNegocioError) as ctx:
            llaveros.reportar_extravio(self.v1, "LLV-1", "No lo encuentro en ningún lado")
        self.assertEqual(ctx.exception.codigo, "traspaso_pendiente")

    def test_anula_devolucion_pendiente(self):
        llaveros.devolver(self.v1, "LLV-1")
        llaveros.reportar_extravio(self.v1, "LLV-1", "Se perdió camino a tesorería")
        self.assertEqual(list(consultas.devoluciones_por_recibir()), [])

    def test_si_aparece_se_resuelve_y_reactiva(self):
        inc = llaveros.reportar_extravio(self.v1, "LLV-1", "Se cayó del vehículo en Av. Providencia")
        arqueos.resolver_incidencia(self.tesorero, inc.pk, "Encontrado en el vehículo")
        self.assertNotIn(self.l1.pk, consultas.llaveros_extraviados())
        llaveros.cambiar_activo(self.tesorero, self.l1, True)
        self.assertEqual(Llavero.objects.get(pk=self.l1.pk).estado, EstadoLlavero.DISPONIBLE)

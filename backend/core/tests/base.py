from unittest import mock

from django.contrib.auth import get_user_model
from django.test import TestCase, override_settings
from django.utils import timezone

from core.catalogos import EstadoLlavero, Rol
from core.models import JornadaTesorero, Llavero, Usuario

from . import simulacion_bd

CLAVE = "clave-demo-123"

# Santiago centro y desplazamientos aproximados hacia el norte.
LAT, LON = -33.4489, -70.6693
A_50_METROS = 0.00045
A_500_METROS = 0.0045


class EscenarioBase(TestCase):
    # Las pruebas heredadas ejercitan el traspaso sin la orden previa del tesorero;
    # las de órdenes (test_ordenes.py) ponen esto en True.
    requiere_orden = False

    @classmethod
    def setUpTestData(cls):
        User = get_user_model()

        def crear(nombre_usuario, nombre, rol):
            u = Usuario.objects.create(nombre_usuario=nombre_usuario, nombre=nombre, rol=rol, activo=True)
            user = User.objects.create(username=nombre_usuario)
            user.set_password(CLAVE)
            user.save()
            return u

        cls.admin = crear("admin", "Ana Admin", Rol.ADMINISTRADOR)
        cls.tesorero = crear("supervisor", "Sara Supervisora", Rol.TESORERO)
        cls.v1 = crear("vig1", "Vigilante Uno", Rol.VIGILANTE)
        cls.v2 = crear("vig2", "Vigilante Dos", Rol.VIGILANTE)
        cls.v3 = crear("vig3", "Vigilante Tres", Rol.VIGILANTE)
        cls.l1 = Llavero.objects.create(codigo="LLV-1", descripcion="ATM Plaza", estado=EstadoLlavero.DISPONIBLE)
        cls.l2 = Llavero.objects.create(codigo="LLV-2", descripcion="ATM Norte", estado=EstadoLlavero.DISPONIBLE)
        cls.l3 = Llavero.objects.create(codigo="LLV-3", estado=EstadoLlavero.OBSERVADO)
        # El tesorero está en jornada: los vigilantes pueden iniciar turno con él.
        JornadaTesorero.objects.create(usuario=cls.tesorero, fecha_inicio=timezone.now())

    def devolver(self, vigilante, codigo, resultado="conforme", observacion=None):
        """Ciclo completo de devolución: el vigilante la solicita y el tesorero la recibe conforme."""
        from core.services import llaveros
        custodia = llaveros.devolver(vigilante, codigo, resultado, observacion)
        _, movimiento, _ = llaveros.recibir_devolucion(self.tesorero, custodia.pk, "conforme")
        return movimiento

    def setUp(self):
        super().setUp()
        regla = override_settings(TRASPASO_REQUIERE_ORDEN=self.requiere_orden)
        regla.enable()
        self.addCleanup(regla.disable)
        if not simulacion_bd.usando_postgres():
            # Sin Supabase, la función atm_interno.confirmar_traspaso se reemplaza por su réplica.
            parche = mock.patch("core.services.traspasos._confirmar_en_bd", simulacion_bd.confirmar_traspaso)
            parche.start()
            self.addCleanup(parche.stop)

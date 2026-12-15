"""Runner de pruebas que crea temporalmente las tablas de negocio.

En producción los modelos de `core` son managed=False (las tablas ya existen en
Supabase). En la base de pruebas no existen, así que se marcan como gestionados
solo durante la ejecución de las pruebas, y se instalan las réplicas de los
triggers de Supabase (core/tests/simulacion_bd.py).
"""
from django.apps import apps
from django.db import connections
from django.test.runner import DiscoverRunner


class UnmanagedTablesTestRunner(DiscoverRunner):
    def setup_test_environment(self, *args, **kwargs):
        self._no_gestionados = [m for m in apps.get_models() if not m._meta.managed]
        for modelo in self._no_gestionados:
            modelo._meta.managed = True
        super().setup_test_environment(*args, **kwargs)

    def setup_databases(self, **kwargs):
        configuracion = super().setup_databases(**kwargs)
        from core.tests import simulacion_bd

        for alias in connections:
            simulacion_bd.instalar(connections[alias])
        return configuracion

    def teardown_test_environment(self, *args, **kwargs):
        super().teardown_test_environment(*args, **kwargs)
        for modelo in self._no_gestionados:
            modelo._meta.managed = False

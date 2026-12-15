from django.apps import AppConfig
from django.conf import settings
from django.db.backends.signals import connection_created


def _fijar_search_path(sender, connection, **kwargs):
    """Las tablas internas de Django van al esquema `django`; las de negocio siguen en `public`.

    Se hace con SET (y no con opciones de arranque) porque funciona también a
    través del Session pooler de Supabase.
    """
    esquema = getattr(settings, "DB_SCHEMA_DJANGO", "")
    if connection.vendor == "postgresql" and esquema:
        with connection.cursor() as cursor:
            cursor.execute(f'SET search_path TO "{esquema}", public')


class CoreConfig(AppConfig):
    name = "core"
    verbose_name = "Núcleo de negocio"

    def ready(self):
        connection_created.connect(_fijar_search_path, dispatch_uid="core_search_path")

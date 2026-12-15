"""Carga usuarios y llaveros de demostración (solo si no existen).

Escribe en la base configurada (Supabase). Ejecutar solo de forma intencional:
    python manage.py datos_demo --password <clave-demo>
"""
from django.contrib.auth import get_user_model
from django.core.management.base import BaseCommand
from django.db import transaction

from core.catalogos import EstadoLlavero, Rol
from core.models import Llavero, Usuario

USUARIOS = [
    ("demo.admin", "Administrador Demo", Rol.ADMINISTRADOR),
    ("demo.tesorero", "Tesorero Demo", Rol.TESORERO),
    ("demo.vigilante1", "Vigilante Uno", Rol.VIGILANTE),
    ("demo.vigilante2", "Vigilante Dos", Rol.VIGILANTE),
]
LLAVEROS = [(f"LLV-{n:04d}", f"Llavero demo {n}", "Zona Centro" if n <= 3 else "Zona Norte") for n in range(1, 7)]


class Command(BaseCommand):
    help = "Crea usuarios (con credencial) y llaveros de demostración si no existen."

    def add_arguments(self, parser):
        parser.add_argument("--password", required=True, help="Contraseña para los usuarios demo (mín. 8 caracteres).")

    @transaction.atomic
    def handle(self, *args, password, **opts):
        User = get_user_model()
        for nombre_usuario, nombre, rol in USUARIOS:
            _, creado = Usuario.objects.get_or_create(
                nombre_usuario=nombre_usuario, defaults={"nombre": nombre, "rol": rol, "activo": True}
            )
            user, _ = User.objects.get_or_create(username=nombre_usuario)
            user.set_password(password)
            user.save()
            self.stdout.write(f"{'+' if creado else '='} usuario {nombre_usuario} [{rol}]")
        for codigo, descripcion, zona in LLAVEROS:
            _, creado = Llavero.objects.get_or_create(
                codigo=codigo, defaults={"descripcion": descripcion, "zona": zona, "estado": EstadoLlavero.DISPONIBLE}
            )
            self.stdout.write(f"{'+' if creado else '='} llavero {codigo}")
        self.stdout.write(self.style.SUCCESS("Datos de demostración listos."))

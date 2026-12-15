"""Crea o actualiza la contraseña de un usuario EXISTENTE de la tabla `usuario`.

Uso:
    python manage.py crear_credencial <nombre_usuario>             (pide la contraseña)
    python manage.py crear_credencial <nombre_usuario> --password X
"""
import getpass

from django.contrib.auth import get_user_model
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.core.management.base import BaseCommand, CommandError

from core.models import Usuario


class Command(BaseCommand):
    help = "Vincula una credencial de acceso (auth_user) con un registro existente de la tabla usuario."

    def add_arguments(self, parser):
        parser.add_argument("nombre_usuario")
        parser.add_argument("--password")

    def handle(self, *args, nombre_usuario, password=None, **opts):
        usuario = Usuario.objects.filter(nombre_usuario=nombre_usuario).first()
        if usuario is None:
            raise CommandError(f"No existe '{nombre_usuario}' en la tabla usuario.")
        if not password:
            password = getpass.getpass("Contraseña: ")
            if password != getpass.getpass("Repita la contraseña: "):
                raise CommandError("Las contraseñas no coinciden.")
        try:
            validate_password(password)
        except ValidationError as e:
            raise CommandError(" ".join(e.messages))

        User = get_user_model()
        user, creado = User.objects.get_or_create(username=nombre_usuario)
        user.set_password(password)
        user.is_active = True
        user.save()
        estado = "" if usuario.activo else " (ATENCIÓN: usuario.activo = false, no podrá ingresar)"
        self.stdout.write(self.style.SUCCESS(
            f"Credencial {'creada' if creado else 'actualizada'} para {usuario.nombre} [{usuario.rol}]{estado}."
        ))

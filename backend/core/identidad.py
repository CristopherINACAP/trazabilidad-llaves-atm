"""Vínculo entre la credencial de Django (auth_user) y la tabla de negocio `usuario`.

auth_user.username == usuario.nombre_usuario. La tabla `usuario` es la fuente de
verdad del rol y del estado activo; auth_user solo guarda la contraseña.
"""
from .models import Usuario


def usuario_de(user):
    """Devuelve el `Usuario` de negocio activo asociado al usuario autenticado, o None."""
    if user is None or not user.is_authenticated:
        return None
    cache = getattr(user, "_usuario_negocio", False)
    if cache is not False:
        return cache
    usuario = Usuario.objects.filter(nombre_usuario=user.get_username(), activo=True).first()
    user._usuario_negocio = usuario
    return usuario


def tiene_rol(usuario, *roles):
    return usuario is not None and usuario.rol_normalizado in roles

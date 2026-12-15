from functools import wraps

from django.contrib import messages
from django.contrib.auth import logout
from django.contrib.auth.views import redirect_to_login
from django.core.exceptions import PermissionDenied
from django.shortcuts import redirect

from core.catalogos import Rol
from core.identidad import usuario_de


def rol_requerido(*roles):
    """Exige sesión iniciada y que `usuario.rol` pertenezca a `roles` (por defecto: roles web)."""
    roles = roles or Rol.WEB

    def decorador(vista):
        @wraps(vista)
        def envoltura(request, *args, **kwargs):
            if not request.user.is_authenticated:
                return redirect_to_login(request.get_full_path())
            usuario = usuario_de(request.user)
            if usuario is None or usuario.rol_normalizado not in Rol.WEB:
                logout(request)
                messages.error(request, "Su usuario no tiene acceso al panel web.")
                return redirect("panel:login")
            if usuario.rol_normalizado not in roles:
                raise PermissionDenied
            request.usuario = usuario
            return vista(request, *args, **kwargs)

        return envoltura

    return decorador

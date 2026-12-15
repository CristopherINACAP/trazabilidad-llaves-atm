from rest_framework.permissions import BasePermission

from core.catalogos import Rol
from core.identidad import usuario_de


class EsUsuarioActivo(BasePermission):
    """Exige credencial válida vinculada a un `usuario` activo. Deja el usuario en request.usuario."""

    message = "Usuario no vinculado o inactivo."

    def has_permission(self, request, view):
        request.usuario = usuario_de(request.user)
        return request.usuario is not None


class EsVigilante(EsUsuarioActivo):
    message = "Operación permitida solo para vigilantes."

    def has_permission(self, request, view):
        return super().has_permission(request, view) and request.usuario.rol_normalizado == Rol.VIGILANTE

from core import catalogos
from core.catalogos import Rol
from core.identidad import usuario_de


def usuario_actual(request):
    usuario = usuario_de(getattr(request, "user", None))
    rol = usuario.rol_normalizado if usuario else None
    contexto = {
        "usuario_actual": usuario,
        "rol_actual": rol,
        "es_admin": rol == Rol.ADMINISTRADOR,
        "es_tesorero": rol == Rol.TESORERO,
        "cat": catalogos,
    }
    if usuario is not None and rol in Rol.WEB:
        from core.services.consultas import contadores_menu

        contexto["menu"] = contadores_menu()
    if usuario is not None and rol == Rol.TESORERO:
        from core.services.jornadas import jornada_activa

        contexto["jornada_actual"] = jornada_activa(usuario)
    return contexto

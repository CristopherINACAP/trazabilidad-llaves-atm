"""Gestión de usuarios (vigilantes, tesoreros y administradores) por el administrador.

Cada usuario tiene dos registros enlazados por el nombre de usuario:
- `usuario` (negocio): nombre, rol y estado activo.
- `auth_user` (Django, esquema django): solo la contraseña.

Eliminar: si el usuario ya tiene historial (turnos, custodias, movimientos, auditoría...),
la base lo impide para no romper la trazabilidad; en ese caso se desactiva.
"""
import re

from django.contrib.auth import get_user_model
from django.contrib.auth.password_validation import validate_password
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.db.models import ProtectedError
from rest_framework.authtoken.models import Token

from core import bitacora
from core.catalogos import Accion, EstadoTurno, Origen, Rol
from core.models import Custodia, Turno, Usuario

from .errores import ReglaNegocioError
from .turnos import exigir_rol

_NOMBRE_USUARIO = re.compile(r"^[a-z0-9][a-z0-9._-]{2,29}$")


def _datos(u):
    return {"nombre": u.nombre, "nombre_usuario": u.nombre_usuario, "rol": u.rol, "activo": u.activo}


def _validar_clave(clave, nombre_usuario):
    try:
        validate_password(clave, get_user_model()(username=nombre_usuario))
    except ValidationError as e:
        raise ReglaNegocioError(" ".join(e.messages), "clave_invalida", 400)


def _exigir_sin_operacion_abierta(usuario, accion):
    """Un vigilante con turno abierto o llaveros a su nombre no puede desactivarse, eliminarse ni cambiar de rol."""
    if Turno.objects.filter(vigilante=usuario, estado__in=EstadoTurno.ABIERTOS).exists():
        raise ReglaNegocioError(f"No se puede {accion}: {usuario.nombre} tiene un turno abierto (en curso o por arquear).",
                                "usuario_con_turno")
    if Custodia.objects.filter(usuario=usuario, fecha_fin__isnull=True).exists():
        raise ReglaNegocioError(f"No se puede {accion}: {usuario.nombre} tiene llaveros en custodia.", "usuario_con_custodia")


def _exigir_otro_admin(usuario, accion):
    """Debe quedar al menos un administrador activo."""
    otros = Usuario.objects.filter(rol__iexact=Rol.ADMINISTRADOR, activo=True).exclude(pk=usuario.pk)
    if usuario.rol_normalizado == Rol.ADMINISTRADOR and not otros.exists():
        raise ReglaNegocioError(f"No se puede {accion} al único administrador activo.", "ultimo_administrador")


def _cerrar_sesiones(nombre_usuario):
    """Invalida los tokens de la app móvil del usuario."""
    Token.objects.filter(user__username=nombre_usuario).delete()


@transaction.atomic
def crear(actor, nombre, nombre_usuario, rol, clave, origen=Origen.WEB):
    exigir_rol(actor, Rol.ADMINISTRADOR)
    nombre = " ".join((nombre or "").split())
    nombre_usuario = (nombre_usuario or "").strip().lower()
    if len(nombre) < 3:
        raise ReglaNegocioError("Ingrese el nombre completo.", "nombre_requerido", 400)
    if not _NOMBRE_USUARIO.match(nombre_usuario):
        raise ReglaNegocioError("El nombre de usuario debe tener 3 a 30 caracteres: letras minúsculas, números, "
                                "punto, guion o guion bajo.", "nombre_usuario_invalido", 400)
    if rol not in Rol.TODOS:
        raise ReglaNegocioError("Rol inválido.", "rol_invalido", 400)
    User = get_user_model()
    if Usuario.objects.filter(nombre_usuario__iexact=nombre_usuario).exists() or \
            User.objects.filter(username__iexact=nombre_usuario).exists():
        raise ReglaNegocioError(f"El nombre de usuario '{nombre_usuario}' ya existe.", "nombre_usuario_duplicado")
    _validar_clave(clave, nombre_usuario)

    usuario = Usuario.objects.create(nombre=nombre, nombre_usuario=nombre_usuario, rol=rol, activo=True)
    user = User(username=nombre_usuario, is_active=True)
    user.set_password(clave)
    user.save()
    bitacora.registrar(actor, "usuario", usuario.pk, Accion.INSERT, origen, "CREAR_USUARIO", _datos(usuario))
    return usuario


@transaction.atomic
def editar(actor, usuario, nombre, rol, activo, clave_nueva=None, origen=Origen.WEB):
    """Edita nombre, rol, estado y, opcionalmente, la contraseña. El nombre de usuario no cambia."""
    exigir_rol(actor, Rol.ADMINISTRADOR)
    usuario = Usuario.objects.select_for_update().get(pk=usuario.pk)
    anteriores = _datos(usuario)
    nombre = " ".join((nombre or "").split())
    if len(nombre) < 3:
        raise ReglaNegocioError("Ingrese el nombre completo.", "nombre_requerido", 400)
    if rol not in Rol.TODOS:
        raise ReglaNegocioError("Rol inválido.", "rol_invalido", 400)
    activo = bool(activo)

    if usuario.pk == actor.pk and (rol != usuario.rol_normalizado or not activo):
        raise ReglaNegocioError("No puede cambiar su propio rol ni desactivarse.", "propio_usuario")
    if usuario.rol_normalizado == Rol.ADMINISTRADOR and (rol != Rol.ADMINISTRADOR or not activo):
        _exigir_otro_admin(usuario, "quitar el rol o desactivar")
    if usuario.rol_normalizado == Rol.VIGILANTE and usuario.activo and (rol != Rol.VIGILANTE or not activo):
        _exigir_sin_operacion_abierta(usuario, "cambiar el rol o desactivar al vigilante")
    if clave_nueva:
        _validar_clave(clave_nueva, usuario.nombre_usuario)

    usuario.nombre, usuario.rol, usuario.activo = nombre, rol, activo
    usuario.save(update_fields=["nombre", "rol", "activo"])

    User = get_user_model()
    user, _ = User.objects.get_or_create(username=usuario.nombre_usuario)
    user.is_active = activo
    if clave_nueva:
        user.set_password(clave_nueva)
    user.save()
    if not activo or rol != anteriores["rol"] or clave_nueva:
        _cerrar_sesiones(usuario.nombre_usuario)

    nuevos = _datos(usuario)
    if clave_nueva:
        nuevos["clave"] = "cambiada"
    bitacora.registrar(actor, "usuario", usuario.pk, Accion.UPDATE, origen, "EDITAR_USUARIO", nuevos, anteriores)
    return usuario


@transaction.atomic
def eliminar(actor, usuario, origen=Origen.WEB):
    """Elimina un usuario sin historial. Si tiene historial, lo desactiva y lo informa.

    Devuelve "eliminado" o "desactivado".
    """
    exigir_rol(actor, Rol.ADMINISTRADOR)
    usuario = Usuario.objects.select_for_update().get(pk=usuario.pk)
    if usuario.pk == actor.pk:
        raise ReglaNegocioError("No puede eliminar su propio usuario.", "propio_usuario")
    _exigir_otro_admin(usuario, "eliminar")
    if usuario.rol_normalizado == Rol.VIGILANTE:
        _exigir_sin_operacion_abierta(usuario, "eliminar al vigilante")
    anteriores = _datos(usuario)

    try:
        with transaction.atomic():
            Usuario.objects.filter(pk=usuario.pk).delete()
        eliminado = True
    except (ProtectedError, IntegrityError):
        eliminado = False

    User = get_user_model()
    _cerrar_sesiones(usuario.nombre_usuario)
    if eliminado:
        User.objects.filter(username=usuario.nombre_usuario).delete()
        bitacora.registrar(actor, "usuario", usuario.pk, Accion.UPDATE, origen, "ELIMINAR_USUARIO",
                           {"eliminado": True}, anteriores)
        return "eliminado"

    if usuario.activo:
        usuario.activo = False
        usuario.save(update_fields=["activo"])
        User.objects.filter(username=usuario.nombre_usuario).update(is_active=False)
    bitacora.registrar(actor, "usuario", usuario.pk, Accion.UPDATE, origen, "DESACTIVAR_USUARIO_CON_HISTORIAL",
                       _datos(usuario), anteriores)
    return "desactivado"


def listar(rol=None, estado=None, texto=None):
    qs = Usuario.objects.all().order_by("rol", "nombre")
    if rol:
        qs = qs.filter(rol__iexact=rol)
    if estado == "activos":
        qs = qs.filter(activo=True)
    elif estado == "inactivos":
        qs = qs.filter(activo=False)
    if texto:
        from django.db.models import Q
        qs = qs.filter(Q(nombre__icontains=texto) | Q(nombre_usuario__icontains=texto))
    return qs

from rest_framework.response import Response
from rest_framework.views import exception_handler

from core.services.errores import ReglaNegocioError


def manejador_excepciones(exc, context):
    """Formato único de error para Flutter: {"error": {"codigo": ..., "mensaje": ...}}."""
    if isinstance(exc, ReglaNegocioError):
        return Response({"error": {"codigo": exc.codigo, "mensaje": exc.mensaje}}, status=exc.status)
    respuesta = exception_handler(exc, context)
    if respuesta is not None:
        detalle = respuesta.data
        if isinstance(detalle, dict) and "detail" in detalle:
            mensaje = detalle.get("detail")
        else:
            mensaje = "Datos inválidos."
            if isinstance(detalle, dict) and detalle:
                campo, errores = next(iter(detalle.items()))
                primero = errores[0] if isinstance(errores, list) and errores else errores
                mensaje = f"Datos inválidos en '{campo}': {primero}"
        codigo = getattr(getattr(exc, "detail", None), "code", None) or getattr(exc, "default_code", "error")
        cuerpo = {"error": {"codigo": str(codigo), "mensaje": str(mensaje)}}
        if not (isinstance(detalle, dict) and "detail" in detalle):
            cuerpo["error"]["campos"] = detalle
        respuesta.data = cuerpo
    return respuesta

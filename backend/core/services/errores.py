class ReglaNegocioError(Exception):
    """Violación de una regla de negocio. `codigo` es estable para que Flutter lo interprete."""

    status = 409

    def __init__(self, mensaje, codigo="regla_negocio", status=None):
        super().__init__(mensaje)
        self.mensaje = mensaje
        self.codigo = codigo
        if status is not None:
            self.status = status


class NoEncontradoError(ReglaNegocioError):
    status = 404

    def __init__(self, mensaje, codigo="no_encontrado"):
        super().__init__(mensaje, codigo)


class PermisoError(ReglaNegocioError):
    status = 403

    def __init__(self, mensaje, codigo="sin_permiso"):
        super().__init__(mensaje, codigo)

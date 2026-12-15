from django import forms
from django.contrib.auth.forms import AuthenticationForm

from core.catalogos import EstadoLlavero, EstadoTraspaso, EstadoTurno, FiltroMovimiento, Rol, etiqueta
from core.identidad import usuario_de
from core.services import consultas


class LoginForm(AuthenticationForm):
    """Login web: solo TESORERO y ADMINISTRADOR con `usuario` activo."""

    error_messages = {
        **AuthenticationForm.error_messages,
        "invalid_login": "Usuario o contraseña incorrectos.",
        "sin_acceso": "Su usuario no tiene acceso al panel web o está inactivo.",
    }

    def clean_username(self):
        return (self.cleaned_data.get("username") or "").strip().lower()

    def confirm_login_allowed(self, user):
        super().confirm_login_allowed(user)
        usuario = usuario_de(user)
        if usuario is None or usuario.rol_normalizado not in Rol.WEB:
            raise forms.ValidationError(self.error_messages["sin_acceso"], code="sin_acceso")


def _opciones(valores, vacio="Todos"):
    return [("", vacio)] + [(v, etiqueta(v)) for v in valores]


def _vigilantes(vacio="Todos"):
    return [("", vacio)] + [(u.pk, u.nombre) for u in consultas.vigilantes()]


class _FiltroBase(forms.Form):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for campo in self.fields.values():
            campo.required = False
            clase = "form-select form-select-sm" if isinstance(campo.widget, forms.Select) else "form-control form-control-sm"
            campo.widget.attrs.setdefault("class", clase)

    def valor(self, nombre):
        return self.cleaned_data.get(nombre) if self.is_valid() else None


class LlaveroForm(forms.Form):
    codigo = forms.CharField(label="Código", max_length=100)
    descripcion = forms.CharField(label="Descripción", max_length=300, required=False)
    zona = forms.CharField(label="Zona", max_length=100, required=False)

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for campo in self.fields.values():
            campo.widget.attrs["class"] = "form-control"


class FiltroLlaverosForm(_FiltroBase):
    q = forms.CharField(label="Buscar")
    estado = forms.ChoiceField(label="Estado", choices=_opciones(EstadoLlavero.TODOS))


class FiltroMovimientosForm(_FiltroBase):
    desde = forms.DateField(label="Desde", widget=forms.DateInput(attrs={"type": "date"}))
    hasta = forms.DateField(label="Hasta", widget=forms.DateInput(attrs={"type": "date"}))
    tipo = forms.ChoiceField(label="Tipo", choices=_opciones(FiltroMovimiento.TODOS))
    vigilante = forms.TypedChoiceField(label="Vigilante", coerce=int, empty_value=None)
    turno = forms.IntegerField(label="Turno N°", min_value=1)

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["vigilante"].choices = _vigilantes()


class FiltroTurnosForm(_FiltroBase):
    desde = forms.DateField(label="Desde", widget=forms.DateInput(attrs={"type": "date"}))
    hasta = forms.DateField(label="Hasta", widget=forms.DateInput(attrs={"type": "date"}))
    vigilante = forms.TypedChoiceField(label="Vigilante", coerce=int, empty_value=None)
    estado = forms.ChoiceField(label="Estado", choices=_opciones(EstadoTurno.TODOS))
    turno = forms.IntegerField(label="Turno N°", min_value=1)

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["vigilante"].choices = _vigilantes()


class FiltroTraspasosForm(_FiltroBase):
    desde = forms.DateField(label="Desde", widget=forms.DateInput(attrs={"type": "date"}))
    hasta = forms.DateField(label="Hasta", widget=forms.DateInput(attrs={"type": "date"}))
    vigilante = forms.TypedChoiceField(label="Vigilante", coerce=int, empty_value=None)
    estado = forms.ChoiceField(label="Estado", choices=_opciones(EstadoTraspaso.TODOS))
    alertas = forms.ChoiceField(label="Alertas", choices=[("", "Todas"), ("con", "Solo con alertas")])

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["vigilante"].choices = _vigilantes()


class FiltroUsuariosForm(_FiltroBase):
    q = forms.CharField(label="Buscar")
    rol = forms.ChoiceField(label="Rol", choices=_opciones(Rol.TODOS))
    estado = forms.ChoiceField(label="Estado", choices=[("", "Todos"), ("activos", "Activos"), ("inactivos", "Inactivos")])


_ROLES = [(Rol.VIGILANTE, "Vigilante"), (Rol.TESORERO, "Supervisor / Tesorero"), (Rol.ADMINISTRADOR, "Administrador")]


class _FormBootstrap(forms.Form):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for campo in self.fields.values():
            if isinstance(campo.widget, forms.CheckboxInput):
                campo.widget.attrs["class"] = "form-check-input"
            elif isinstance(campo.widget, forms.Select):
                campo.widget.attrs["class"] = "form-select"
            else:
                campo.widget.attrs["class"] = "form-control"


class UsuarioNuevoForm(_FormBootstrap):
    nombre = forms.CharField(label="Nombre completo", max_length=120)
    nombre_usuario = forms.CharField(label="Nombre de usuario", max_length=30,
                                     help_text="Minúsculas, números, punto o guion. Ej.: jperez. No se puede cambiar después.")
    rol = forms.ChoiceField(label="Rol", choices=_ROLES)
    clave = forms.CharField(label="Contraseña", min_length=8, widget=forms.PasswordInput(attrs={"autocomplete": "new-password"}),
                            help_text="Mínimo 8 caracteres.")
    clave2 = forms.CharField(label="Repita la contraseña", widget=forms.PasswordInput(attrs={"autocomplete": "new-password"}))

    def clean(self):
        datos = super().clean()
        if datos.get("clave") and datos.get("clave") != datos.get("clave2"):
            self.add_error("clave2", "Las contraseñas no coinciden.")
        return datos


class UsuarioEditarForm(_FormBootstrap):
    nombre = forms.CharField(label="Nombre completo", max_length=120)
    rol = forms.ChoiceField(label="Rol", choices=_ROLES)
    activo = forms.BooleanField(label="Activo (puede ingresar)", required=False)
    clave = forms.CharField(label="Nueva contraseña", required=False, min_length=8,
                            widget=forms.PasswordInput(attrs={"autocomplete": "new-password"}),
                            help_text="Déjela en blanco para mantener la actual. Al cambiarla se cierra su sesión en la app.")
    clave2 = forms.CharField(label="Repita la nueva contraseña", required=False, widget=forms.PasswordInput(attrs={"autocomplete": "new-password"}))

    def clean(self):
        datos = super().clean()
        if (datos.get("clave") or datos.get("clave2")) and datos.get("clave") != datos.get("clave2"):
            self.add_error("clave2", "Las contraseñas no coinciden.")
        return datos


class ConfiguracionForm(_FormBootstrap):
    radio = forms.IntegerField(label="Distancia máxima entre vigilantes (metros)", min_value=10, max_value=1000)
    max_retiros = forms.IntegerField(label="Máximo de llaveros retirados por turno", min_value=1, max_value=50)
    vigencia = forms.IntegerField(label="Vigencia de un traspaso programado (minutos)", min_value=15, max_value=720, required=False)


class FiltroCustodiaForm(_FiltroBase):
    vigilante = forms.TypedChoiceField(label="Vigilante", coerce=int, empty_value=None)

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["vigilante"].choices = _vigilantes()


class ArqueoForm(forms.Form):
    resultado = forms.ChoiceField(
        label="Resultado",
        choices=[("conciliado", "Conciliado sin diferencias"), ("con_diferencias", "Con diferencias")],
        widget=forms.Select(attrs={"class": "form-select"}),
    )
    observacion = forms.CharField(
        label="Observación", required=False, max_length=1000,
        widget=forms.Textarea(attrs={"class": "form-control", "rows": 3}),
    )


class ResolverIncidenciaForm(forms.Form):
    observacion = forms.CharField(
        label="Resolución", max_length=1000, widget=forms.Textarea(attrs={"class": "form-control", "rows": 2})
    )

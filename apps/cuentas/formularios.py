from django import forms
from django.contrib.auth.forms import (
    AuthenticationForm,
    PasswordChangeForm,
    PasswordResetForm,
    SetPasswordForm,
    UserChangeForm,
    UserCreationForm,
)

from apps.nucleo.formularios import EstiloFormMixin

from .models import Usuario


class IngresoForm(EstiloFormMixin, AuthenticationForm):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["username"].label = "Correo electrónico"
        self.fields["username"].widget.attrs.update({"autocomplete": "email", "inputmode": "email"})

    error_messages = {
        **AuthenticationForm.error_messages,
        "invalid_login": "Correo o contraseña incorrectos.",
        "inactive": "Este usuario está desactivado.",
    }


class RecuperarForm(EstiloFormMixin, PasswordResetForm):
    pass


class CrearContrasenaForm(EstiloFormMixin, SetPasswordForm):
    pass


class CambiarContrasenaForm(EstiloFormMixin, PasswordChangeForm):
    pass


class InvitacionForm(EstiloFormMixin, forms.Form):
    nombres = forms.CharField(label="Nombres", max_length=150)
    apellidos = forms.CharField(label="Apellidos", max_length=150, required=False)
    email = forms.EmailField(label="Correo electrónico")


class UsuarioCreacionAdminForm(UserCreationForm):
    class Meta:
        model = Usuario
        fields = ("email", "rol")


class UsuarioEdicionAdminForm(UserChangeForm):
    class Meta:
        model = Usuario
        fields = "__all__"

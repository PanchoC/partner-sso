from django.contrib import messages
from django.contrib.auth import views as auth_views
from django.urls import reverse_lazy

from .formularios import CambiarContrasenaForm, CrearContrasenaForm, IngresoForm, RecuperarForm


class IngresarView(auth_views.LoginView):
    template_name = "cuentas/ingresar.html"
    authentication_form = IngresoForm
    redirect_authenticated_user = True


class RecuperarView(auth_views.PasswordResetView):
    """Recuperación de contraseña por correo (solo usuarios que ya crearon su contraseña)."""

    template_name = "cuentas/recuperar.html"
    form_class = RecuperarForm
    email_template_name = "cuentas/correo/recuperar.txt"
    subject_template_name = "cuentas/correo/recuperar_asunto.txt"
    success_url = reverse_lazy("cuentas:recuperar_enviado")


class CrearContrasenaView(auth_views.PasswordResetConfirmView):
    """Sirve para el enlace de invitación y para el de recuperación. Cada enlace vale una vez."""

    template_name = "cuentas/crear_contrasena.html"
    form_class = CrearContrasenaForm
    success_url = reverse_lazy("cuentas:contrasena_lista")


class CambiarContrasenaView(auth_views.PasswordChangeView):
    template_name = "cuentas/cambiar_contrasena.html"
    form_class = CambiarContrasenaForm
    success_url = reverse_lazy("nucleo:inicio")

    def form_valid(self, form):
        messages.success(self.request, "Su contraseña fue actualizada.")
        return super().form_valid(form)

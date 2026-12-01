from django.contrib.auth import views as auth_views
from django.urls import path
from django.views.generic import TemplateView

from . import views

app_name = "cuentas"

urlpatterns = [
    path("ingresar/", views.IngresarView.as_view(), name="login"),
    path("salir/", auth_views.LogoutView.as_view(), name="logout"),
    path("recuperar/", views.RecuperarView.as_view(), name="recuperar"),
    path(
        "recuperar/enviado/",
        TemplateView.as_view(template_name="cuentas/recuperar_enviado.html"),
        name="recuperar_enviado",
    ),
    path("contrasena/<uidb64>/<token>/", views.CrearContrasenaView.as_view(), name="crear_contrasena"),
    path(
        "contrasena/lista/",
        TemplateView.as_view(template_name="cuentas/contrasena_lista.html"),
        name="contrasena_lista",
    ),
    path("cambiar-contrasena/", views.CambiarContrasenaView.as_view(), name="cambiar_contrasena"),
]

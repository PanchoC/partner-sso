"""Lógica de negocio de usuarios: invitaciones y enlaces para crear la contraseña.

El cliente nunca recibe una contraseña por correo. Recibe un enlace firmado que sirve
una sola vez: al crear la contraseña, el enlace deja de ser válido.
"""
from django.conf import settings
from django.contrib.auth.tokens import default_token_generator
from django.core.exceptions import ValidationError
from django.core.mail import send_mail
from django.db import transaction
from django.template.loader import render_to_string
from django.urls import reverse
from django.utils.encoding import force_bytes
from django.utils.http import urlsafe_base64_encode

from .models import AccesoEmpresa, Usuario


def construir_enlace_contrasena(usuario):
    uid = urlsafe_base64_encode(force_bytes(usuario.pk))
    token = default_token_generator.make_token(usuario)
    ruta = reverse("cuentas:crear_contrasena", kwargs={"uidb64": uid, "token": token})
    return settings.SITIO_URL.rstrip("/") + ruta


def enviar_invitacion(usuario, empresa):
    contexto = {
        "usuario": usuario,
        "empresa": empresa,
        "enlace": construir_enlace_contrasena(usuario),
        "horas_vigencia": settings.PASSWORD_RESET_TIMEOUT // 3600,
        "plataforma": settings.PLATAFORMA_NOMBRE,
    }
    asunto = render_to_string("cuentas/correo/invitacion_asunto.txt", contexto).strip()
    cuerpo = render_to_string("cuentas/correo/invitacion.txt", contexto)
    send_mail(asunto, cuerpo, None, [usuario.email])


@transaction.atomic
def invitar_usuario_cliente(*, empresa, email, nombres, apellidos="", invitado_por=None):
    """Crea (o reutiliza) un usuario cliente, le da acceso a la empresa y le envía la invitación.

    Devuelve ``(usuario, es_nuevo)``. Lanza ValidationError si el correo pertenece a
    personal de la consultora.
    """
    email = Usuario.objects.normalize_email(email).lower()
    usuario = Usuario.objects.filter(email__iexact=email).first()
    es_nuevo = usuario is None

    if es_nuevo:
        usuario = Usuario(email=email, first_name=nombres, last_name=apellidos, rol=Usuario.Rol.CLIENTE)
        usuario.set_unusable_password()
        usuario.save()
    elif not usuario.es_cliente:
        raise ValidationError(
            "Este correo pertenece a personal de la consultora y no puede recibir un acceso de cliente."
        )

    acceso, creado = AccesoEmpresa.objects.get_or_create(
        usuario=usuario, empresa=empresa, defaults={"invitado_por": invitado_por}
    )
    if not creado and not acceso.activo:
        acceso.activo = True
        acceso.save(update_fields=["activo", "actualizado"])

    enviar_invitacion(usuario, empresa)
    return usuario, es_nuevo

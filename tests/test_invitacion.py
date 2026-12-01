"""Invitación de usuarios cliente: enlace de un solo uso y nunca contraseñas por correo."""
import re

import pytest
from django.core import mail
from django.urls import reverse

from apps.cuentas.models import AccesoEmpresa, Usuario

pytestmark = pytest.mark.django_db
NUEVA_CLAVE = "Nueva-Clave-Segura-2026"


def invitar(client, escenario, email="nuevo@empresa-a.com"):
    client.force_login(escenario.tecnico_a)
    url = reverse("empresas:invitar", args=[escenario.empresa_a.pk])
    return client.post(url, {"nombres": "Ana", "apellidos": "Pérez", "email": email})


def enlace_del_correo():
    coincidencia = re.search(r"http://testserver(/cuentas/contrasena/\S+/)", mail.outbox[-1].body)
    assert coincidencia, "El correo no contiene el enlace"
    return coincidencia.group(1)


def test_invitacion_crea_usuario_cliente_sin_contrasena(client, escenario):
    respuesta = invitar(client, escenario)
    assert respuesta.status_code == 302

    usuario = Usuario.objects.get(email="nuevo@empresa-a.com")
    assert usuario.rol == Usuario.Rol.CLIENTE
    assert not usuario.has_usable_password()
    assert AccesoEmpresa.objects.filter(usuario=usuario, empresa=escenario.empresa_a, activo=True).exists()

    assert len(mail.outbox) == 1
    assert mail.outbox[0].to == ["nuevo@empresa-a.com"]
    assert "Empresa A" in mail.outbox[0].subject


def test_enlace_sirve_una_sola_vez(client, escenario):
    invitar(client, escenario)
    enlace = enlace_del_correo()
    client.logout()

    # Primer uso: Django redirige a la URL interna del formulario.
    respuesta = client.get(enlace)
    assert respuesta.status_code == 302
    respuesta = client.post(respuesta.url, {"new_password1": NUEVA_CLAVE, "new_password2": NUEVA_CLAVE})
    assert respuesta.status_code == 302
    assert respuesta.url == reverse("cuentas:contrasena_lista")

    usuario = Usuario.objects.get(email="nuevo@empresa-a.com")
    assert usuario.check_password(NUEVA_CLAVE)

    # Segundo uso: el enlace ya no es válido.
    client.cookies.clear()
    respuesta = client.get(enlace)
    assert respuesta.status_code == 200
    assert respuesta.context["validlink"] is False


def test_no_se_puede_invitar_a_personal_de_la_consultora(client, escenario):
    respuesta = invitar(client, escenario, email=escenario.tecnico_b.email)
    assert respuesta.status_code == 200
    assert "email" in respuesta.context["form"].errors
    assert not AccesoEmpresa.objects.filter(usuario=escenario.tecnico_b).exists()
    assert len(mail.outbox) == 0


def test_invitar_usuario_existente_agrega_empresa(client, escenario):
    """Grupo empresarial: el gerente de B recibe acceso también a A, sin crear otro usuario."""
    invitar(client, escenario, email=escenario.cliente_b.email)
    assert Usuario.objects.filter(email=escenario.cliente_b.email).count() == 1
    assert set(escenario.cliente_b.accesos.values_list("empresa", flat=True)) == {
        escenario.empresa_a.pk, escenario.empresa_b.pk,
    }


def test_tecnico_no_invita_en_empresa_ajena(client, escenario):
    client.force_login(escenario.tecnico_a)
    url = reverse("empresas:invitar", args=[escenario.empresa_b.pk])
    assert client.post(url, {"nombres": "X", "email": "x@x.com"}).status_code == 404
    assert len(mail.outbox) == 0


def test_revocar_y_reenviar_acceso(client, escenario):
    acceso = AccesoEmpresa.objects.get(usuario=escenario.cliente_a)
    client.force_login(escenario.tecnico_a)

    client.post(reverse("empresas:acceso_revocar", args=[escenario.empresa_a.pk, acceso.pk]))
    acceso.refresh_from_db()
    assert acceso.activo is False

    client.post(reverse("empresas:acceso_reenviar", args=[escenario.empresa_a.pk, acceso.pk]))
    acceso.refresh_from_db()
    assert acceso.activo is True
    assert len(mail.outbox) == 1


def test_estado_del_servicio(client):
    respuesta = client.get(reverse("nucleo:salud"))
    assert respuesta.status_code == 200
    assert respuesta.json() == {"estado": "ok"}

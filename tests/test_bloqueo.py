"""Bloqueo por intentos fallidos (django-axes), con el bloqueo activado como en producción."""
import pytest
from django.urls import reverse

from apps.cuentas.models import Usuario

pytestmark = pytest.mark.django_db
CLAVE = "Clave-Segura-2026"


@pytest.fixture
def axes_activo(settings):
    settings.AXES_ENABLED = True
    settings.AXES_FAILURE_LIMIT = 5
    from axes.models import AccessAttempt

    AccessAttempt.objects.all().delete()


def ingresar(client, email, clave):
    return client.post(reverse("cuentas:login"), {"username": email, "password": clave}, REMOTE_ADDR="10.0.0.5")


def test_bloqueo_impide_entrar_incluso_con_la_clave_correcta(client, axes_activo):
    Usuario.objects.create_user(email="gerente@empresa.com", password=CLAVE)
    for _ in range(5):
        ingresar(client, "gerente@empresa.com", "incorrecta")
    respuesta = ingresar(client, "gerente@empresa.com", CLAVE)
    assert respuesta.status_code == 429
    assert "Acceso bloqueado" in respuesta.content.decode()
    assert "_auth_user_id" not in client.session


def test_bloqueo_es_por_usuario(client, axes_activo):
    Usuario.objects.create_user(email="atacado@empresa.com", password=CLAVE)
    Usuario.objects.create_user(email="otro@empresa.com", password=CLAVE)
    for _ in range(5):
        ingresar(client, "atacado@empresa.com", "incorrecta")
    assert ingresar(client, "otro@empresa.com", CLAVE).status_code == 302


def test_menos_de_cinco_fallos_no_bloquean(client, axes_activo):
    Usuario.objects.create_user(email="gerente@empresa.com", password=CLAVE)
    for _ in range(4):
        ingresar(client, "gerente@empresa.com", "incorrecta")
    assert ingresar(client, "gerente@empresa.com", CLAVE).status_code == 302

"""El usuario cliente solo consulta; el técnico edita únicamente sus empresas."""
import pytest
from django.urls import reverse

from apps.empresas.models import CentroTrabajo, Empresa

pytestmark = pytest.mark.django_db


def test_cliente_no_puede_editar_su_empresa(client, escenario):
    client.force_login(escenario.cliente_a)
    url = reverse("empresas:editar", args=[escenario.empresa_a.pk])
    assert client.get(url).status_code == 403
    assert client.post(url, {"razon_social": "Cambiada"}).status_code == 403
    escenario.empresa_a.refresh_from_db()
    assert escenario.empresa_a.razon_social == "Empresa A"


def test_cliente_no_puede_crear_sedes(client, escenario):
    client.force_login(escenario.cliente_a)
    url = reverse("empresas:sede_crear", args=[escenario.empresa_a.pk])
    respuesta = client.post(url, {"nombre": "Nueva", "numero_trabajadores": 5, "activo": "on"})
    assert respuesta.status_code == 403
    assert not CentroTrabajo.objects.exists()


def test_cliente_no_puede_invitar_ni_crear_empresas(client, escenario):
    client.force_login(escenario.cliente_a)
    assert client.get(reverse("empresas:invitar", args=[escenario.empresa_a.pk])).status_code == 403
    assert client.get(reverse("empresas:crear")).status_code == 403


def test_cliente_ve_aviso_de_solo_lectura(client, escenario):
    client.force_login(escenario.cliente_a)
    respuesta = client.get(reverse("empresas:detalle", args=[escenario.empresa_a.pk]))
    assert respuesta.context["puede_editar"] is False
    assert respuesta.context["accesos"] is None  # no ve la gestión de usuarios


def test_tecnico_registra_sede_en_su_empresa(client, escenario):
    client.force_login(escenario.tecnico_a)
    url = reverse("empresas:sede_crear", args=[escenario.empresa_a.pk])
    respuesta = client.post(url, {"nombre": "Planta", "ciudad": "Quito", "numero_trabajadores": 12, "activo": "on"})
    assert respuesta.status_code == 302
    sede = CentroTrabajo.objects.get()
    assert sede.empresa == escenario.empresa_a
    escenario.empresa_a.refresh_from_db()
    assert escenario.empresa_a.categoria == Empresa.Categoria.MAS_DE_10


def test_tecnico_no_puede_reasignar_tecnico(client, escenario):
    client.force_login(escenario.tecnico_a)
    url = reverse("empresas:editar", args=[escenario.empresa_a.pk])
    datos = {
        "razon_social": "Empresa A", "identificacion_fiscal": escenario.empresa_a.identificacion_fiscal,
        "pais": escenario.empresa_a.pais_id, "nivel_riesgo": "medio", "numero_trabajadores": 5,
        "plan": "outsourcing", "origen": "comercial", "estado": "activo",
        "tecnico_asignado": escenario.tecnico_b.pk,  # intento de reasignación
    }
    assert client.post(url, datos).status_code == 302
    escenario.empresa_a.refresh_from_db()
    assert escenario.empresa_a.tecnico_asignado == escenario.tecnico_a


def test_tecnico_crea_empresa_y_queda_asignado(client, escenario, pais):
    client.force_login(escenario.tecnico_a)
    datos = {
        "razon_social": "Nueva S.A.", "identificacion_fiscal": "1799999999001", "pais": pais.pk,
        "nivel_riesgo": "alto", "numero_trabajadores": 4, "plan": "plan_integral",
        "origen": "comercial", "estado": "activo",
    }
    respuesta = client.post(reverse("empresas:crear"), datos)
    assert respuesta.status_code == 302
    nueva = Empresa.objects.get(razon_social="Nueva S.A.")
    assert nueva.tecnico_asignado == escenario.tecnico_a
    assert nueva.categoria == Empresa.Categoria.HASTA_10

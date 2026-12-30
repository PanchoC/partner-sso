"""Aislamiento entre empresas: ningún cliente ni técnico ve datos que no le corresponden."""
import pytest
from django.urls import reverse

from apps.cuentas.models import AccesoEmpresa
from apps.empresas.models import Empresa

pytestmark = pytest.mark.django_db


def detalle(empresa):
    return reverse("empresas:detalle", args=[empresa.pk])


def test_queryset_visibles_por_rol(escenario):
    e = escenario
    visibles = Empresa.objects.visibles_para
    assert set(visibles(e.admin)) == {e.empresa_a, e.empresa_b}
    assert set(visibles(e.tecnico_a)) == {e.empresa_a}
    assert set(visibles(e.cliente_a)) == {e.empresa_a}
    assert set(visibles(e.cliente_b)) == {e.empresa_b}


def test_cliente_ve_su_empresa_pero_no_la_ajena(client, escenario):
    client.force_login(escenario.cliente_a)
    assert client.get(detalle(escenario.empresa_a)).status_code == 200
    # 404 y no 403: no se revela que la otra empresa existe.
    assert client.get(detalle(escenario.empresa_b)).status_code == 404


def test_cliente_no_accede_a_sedes_ni_contactos_ajenos(client, escenario):
    from apps.empresas.models import CentroTrabajo

    sede_b = CentroTrabajo.objects.create(empresa=escenario.empresa_b, nombre="Sede B", numero_trabajadores=3)
    client.force_login(escenario.cliente_a)
    url = reverse("empresas:sede_editar", args=[escenario.empresa_b.pk, sede_b.pk])
    assert client.get(url).status_code == 404


def test_sede_de_otra_empresa_no_se_puede_editar_cambiando_la_url(client, escenario):
    """Un técnico no puede editar una sede ajena poniendo su empresa en la URL."""
    from apps.empresas.models import CentroTrabajo

    sede_b = CentroTrabajo.objects.create(empresa=escenario.empresa_b, nombre="Sede B", numero_trabajadores=3)
    client.force_login(escenario.tecnico_a)
    url = reverse("empresas:sede_editar", args=[escenario.empresa_a.pk, sede_b.pk])
    assert client.get(url).status_code == 404


def test_cliente_no_ve_el_listado_general(client, escenario):
    client.force_login(escenario.cliente_a)
    assert client.get(reverse("empresas:lista")).status_code == 403


def test_tecnico_solo_lista_sus_empresas(client, escenario):
    client.force_login(escenario.tecnico_a)
    respuesta = client.get(reverse("empresas:lista"))
    assert respuesta.status_code == 200
    assert list(respuesta.context["empresas"]) == [escenario.empresa_a]
    assert client.get(detalle(escenario.empresa_b)).status_code == 404


def test_superadmin_ve_todas(client, escenario):
    client.force_login(escenario.admin)
    respuesta = client.get(reverse("empresas:lista"))
    assert {e.pk for e in respuesta.context["empresas"]} == {escenario.empresa_a.pk, escenario.empresa_b.pk}


def test_acceso_revocado_deja_de_ver_la_empresa(client, escenario):
    AccesoEmpresa.objects.filter(usuario=escenario.cliente_a).update(activo=False)
    client.force_login(escenario.cliente_a)
    assert client.get(detalle(escenario.empresa_a)).status_code == 404


def test_selector_no_permite_activar_empresa_ajena(client, escenario):
    client.force_login(escenario.cliente_a)
    respuesta = client.post(reverse("nucleo:seleccionar_empresa"), {"empresa": escenario.empresa_b.pk})
    assert respuesta.status_code == 404
    assert client.session.get("empresa_activa_id") != escenario.empresa_b.pk


def test_grupo_empresarial_cambia_de_empresa(client, escenario):
    AccesoEmpresa.objects.create(usuario=escenario.cliente_a, empresa=escenario.empresa_b)
    client.force_login(escenario.cliente_a)
    respuesta = client.post(reverse("nucleo:seleccionar_empresa"), {"empresa": escenario.empresa_b.pk})
    assert respuesta.status_code == 302
    assert client.session["empresa_activa_id"] == escenario.empresa_b.pk
    assert client.get(reverse("nucleo:inicio")).url == reverse("tableros:empresa", args=[escenario.empresa_b.pk])


def test_inicio_lleva_al_cliente_a_su_empresa(client, escenario):
    client.force_login(escenario.cliente_a)
    respuesta = client.get(reverse("nucleo:inicio"))
    assert respuesta.status_code == 302
    assert respuesta.url == reverse("tableros:empresa", args=[escenario.empresa_a.pk])


def test_anonimo_es_enviado_al_ingreso(client, escenario):
    respuesta = client.get(detalle(escenario.empresa_a))
    assert respuesta.status_code == 302
    assert reverse("cuentas:login") in respuesta.url

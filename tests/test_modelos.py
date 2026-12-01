"""Reglas de negocio calculadas: categoría de la empresa y organismo paritario por sede."""
import pytest

from apps.empresas.models import CentroTrabajo, Empresa

Cat = Empresa.Categoria
Org = CentroTrabajo.OrganismoParitario


@pytest.mark.parametrize(
    "trabajadores, categoria",
    [(1, Cat.HASTA_10), (10, Cat.HASTA_10), (11, Cat.MAS_DE_10), (300, Cat.MAS_DE_10)],
)
def test_categoria_segun_trabajadores(crear_empresa, trabajadores, categoria):
    empresa = crear_empresa(trabajadores=trabajadores)
    empresa.refresh_from_db()
    assert empresa.categoria == categoria


@pytest.mark.parametrize(
    "trabajadores, organismo",
    [(0, None), (1, Org.PARTICIPACION_DIRECTA), (9, Org.PARTICIPACION_DIRECTA), (10, Org.DELEGADO),
     (49, Org.DELEGADO), (50, Org.COMITE), (500, Org.COMITE)],
)
def test_organismo_paritario_por_sede(trabajadores, organismo):
    assert CentroTrabajo.organismo_para(trabajadores) == organismo


def test_total_de_trabajadores_suma_las_sedes(crear_empresa):
    empresa = crear_empresa(trabajadores=5)
    assert empresa.categoria == Cat.HASTA_10

    CentroTrabajo.objects.create(empresa=empresa, nombre="Matriz", numero_trabajadores=8, es_matriz=True)
    sucursal = CentroTrabajo.objects.create(empresa=empresa, nombre="Sucursal", numero_trabajadores=6)
    empresa.refresh_from_db()
    assert empresa.numero_trabajadores == 14
    assert empresa.categoria == Cat.MAS_DE_10

    sucursal.delete()
    empresa.refresh_from_db()
    assert empresa.numero_trabajadores == 8
    assert empresa.categoria == Cat.HASTA_10


def test_sede_inactiva_no_suma(crear_empresa):
    empresa = crear_empresa()
    CentroTrabajo.objects.create(empresa=empresa, nombre="Matriz", numero_trabajadores=7)
    CentroTrabajo.objects.create(empresa=empresa, nombre="Cerrada", numero_trabajadores=30, activo=False)
    empresa.refresh_from_db()
    assert empresa.numero_trabajadores == 7


def test_bitacora_registra_cambios(crear_empresa):
    empresa = crear_empresa(trabajadores=5)
    empresa.estado = Empresa.Estado.SUSPENDIDO
    empresa.save()
    assert empresa.history.count() == 2
    assert empresa.history.first().estado == Empresa.Estado.SUSPENDIDO

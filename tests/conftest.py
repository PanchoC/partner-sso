from types import SimpleNamespace

import pytest

from apps.cuentas.models import AccesoEmpresa, Usuario
from apps.empresas.models import Empresa
from apps.nucleo.models import Pais

CLAVE = "Clave-Segura-2026"


@pytest.fixture
def pais(db):
    return Pais.objects.create(codigo="EC", nombre="Ecuador")


@pytest.fixture
def crear_usuario(db):
    def _crear(email, rol=Usuario.Rol.CLIENTE, **campos):
        return Usuario.objects.create_user(email=email, password=CLAVE, rol=rol, **campos)

    return _crear


@pytest.fixture
def crear_empresa(pais):
    contador = {"n": 0}

    def _crear(razon_social="Empresa", trabajadores=5, **campos):
        contador["n"] += 1
        return Empresa.objects.create(
            razon_social=razon_social,
            identificacion_fiscal=f"17900000{contador['n']:02d}001",
            pais=pais,
            numero_trabajadores=trabajadores,
            **campos,
        )

    return _crear


@pytest.fixture
def escenario(crear_usuario, crear_empresa):
    """Dos empresas con su técnico y su gerente cada una, más un superadministrador."""
    admin = crear_usuario("admin@partner.com", Usuario.Rol.SUPERADMIN)
    tecnico_a = crear_usuario("tecnico.a@partner.com", Usuario.Rol.TECNICO)
    tecnico_b = crear_usuario("tecnico.b@partner.com", Usuario.Rol.TECNICO)
    empresa_a = crear_empresa("Empresa A", tecnico_asignado=tecnico_a)
    empresa_b = crear_empresa("Empresa B", tecnico_asignado=tecnico_b)
    cliente_a = crear_usuario("gerente@empresa-a.com")
    cliente_b = crear_usuario("gerente@empresa-b.com")
    AccesoEmpresa.objects.create(usuario=cliente_a, empresa=empresa_a)
    AccesoEmpresa.objects.create(usuario=cliente_b, empresa=empresa_b)
    return SimpleNamespace(
        admin=admin,
        tecnico_a=tecnico_a,
        tecnico_b=tecnico_b,
        empresa_a=empresa_a,
        empresa_b=empresa_b,
        cliente_a=cliente_a,
        cliente_b=cliente_b,
    )

"""Catálogo normativo: carga inicial de Ecuador e importación/exportación Excel."""
from io import BytesIO

import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.urls import reverse
from openpyxl import load_workbook

from apps.normativa import excel
from apps.normativa.models import GrupoRequisito, Norma, ReglaOrganismoParitario, Requisito
from apps.nucleo.models import Pais

pytestmark = pytest.mark.django_db
XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"


@pytest.fixture
def ecuador():
    call_command("cargar_catalogos")
    call_command("cargar_normativa")
    return Pais.objects.get(codigo="EC")


def test_carga_inicial_ecuador(ecuador):
    requisitos = Requisito.objects.filter(norma__pais=ecuador)
    assert requisitos.count() == 17
    assert not requisitos.filter(validado=True).exists(), "Todo debe quedar pendiente de validación técnica"
    assert requisitos.get(codigo="EC-DOC-01").aplica_a == "1-10"
    assert requisitos.get(codigo="EC-DOC-02").vigencia_meses == 24
    assert requisitos.get(codigo="EC-PAR-03").organismo_paritario == "comite"
    assert ReglaOrganismoParitario.objects.filter(pais=ecuador).count() == 3


def test_carga_inicial_es_idempotente_y_respeta_ediciones(ecuador):
    requisito = Requisito.objects.get(codigo="EC-POL-01")
    requisito.peso = 5
    requisito.validado = True
    requisito.save()
    call_command("cargar_normativa")
    requisito.refresh_from_db()
    assert Requisito.objects.count() == 17
    assert requisito.peso == 5 and requisito.validado


def test_exportar_e_importar_ida_y_vuelta(ecuador):
    libro = load_workbook(BytesIO(excel.exportar()))
    hoja = libro["Requisitos"]
    assert hoja.max_row == 18  # encabezado + 17
    encabezados = [c.value for c in hoja[1]]
    fila = next(r for r in hoja.iter_rows(min_row=2) if r[encabezados.index("Código")].value == "EC-POL-01")
    fila[encabezados.index("Peso")].value = 4
    fila[encabezados.index("Validado (SI/NO)")].value = "SI"
    hoja.append(["EC", "acuerdo", "MDT-2025-999", "Acuerdo nuevo", "Grupo nuevo", "EC-NEW-01", "Requisito nuevo",
                 "Art. 1", "mas-10", "todos", "", "sede", "comite", 12, "Acta", 2, "NO", "SI"])
    salida = BytesIO()
    libro.save(salida)
    salida.seek(0)

    resultado = excel.importar(salida)
    assert resultado.ok, resultado.errores
    assert (resultado.creados, resultado.actualizados) == (1, 17)
    pol = Requisito.objects.get(codigo="EC-POL-01")
    assert pol.peso == 4 and pol.validado
    nuevo = Requisito.objects.get(codigo="EC-NEW-01")
    assert nuevo.norma.numero == "MDT-2025-999" and nuevo.grupo.nombre == "Grupo nuevo"
    assert nuevo.ambito == "sede" and nuevo.organismo_paritario == "comite" and nuevo.vigencia_meses == 12


def test_importacion_con_errores_no_guarda_nada(ecuador):
    libro = load_workbook(BytesIO(excel.exportar()))
    hoja = libro["Requisitos"]
    hoja.append(["EC", "decreto", "255", "", "General", "EC-OK-01", "Válido", "", "ambas", "todos", "", "empresa",
                 "", "", "", 1, "NO", "SI"])
    hoja.append(["XX", "decreto", "1", "", "General", "EC-MAL-01", "País inexistente", "", "todas", "todos", "",
                 "empresa", "delegado", "", "", 0, "TAL VEZ", "SI"])
    salida = BytesIO()
    libro.save(salida)
    salida.seek(0)
    antes = Requisito.objects.count()

    resultado = excel.importar(salida)
    assert not resultado.ok
    texto = " ".join(resultado.errores)
    for esperado in ("Fila 20", "XX", "todas", "Solo sedes con", "peso", "validado"):
        assert esperado in texto
    assert Requisito.objects.count() == antes
    assert not Requisito.objects.filter(codigo="EC-OK-01").exists()


def test_importar_archivo_que_no_es_excel(ecuador):
    resultado = excel.importar(BytesIO(b"no es un excel"))
    assert not resultado.ok


def test_permisos_del_catalogo(client, escenario, ecuador):
    exportar = reverse("normativa:exportar")
    importar = reverse("normativa:importar")
    client.force_login(escenario.cliente_a)
    assert client.get(reverse("normativa:catalogo")).status_code == 403
    assert client.get(exportar).status_code == 403

    client.force_login(escenario.tecnico_a)
    assert client.get(reverse("normativa:catalogo")).status_code == 200
    respuesta = client.get(exportar)
    assert respuesta.status_code == 200 and respuesta["Content-Type"] == XLSX
    assert client.get(importar).status_code == 403  # solo el superadministrador importa

    client.force_login(escenario.admin)
    archivo = SimpleUploadedFile("catalogo.xlsx", excel.exportar(), content_type=XLSX)
    respuesta = client.post(importar, {"archivo": archivo})
    assert respuesta.status_code == 302


def test_modelo_unico_por_norma(ecuador):
    from django.db import IntegrityError, transaction

    norma = Norma.objects.get(numero="255")
    with pytest.raises(IntegrityError), transaction.atomic():
        Requisito.objects.create(norma=norma, grupo=GrupoRequisito.objects.first(), codigo="EC-PAR-01", descripcion="x")

"""Reportes: PDF y Excel, borradores, publicación, permisos y generación mensual."""
from datetime import date
from io import BytesIO

import pytest
from django.core import mail
from django.core.management import call_command
from django.urls import reverse
from openpyxl import load_workbook

from apps.cumplimiento.models import NivelCalificacion
from apps.cumplimiento.servicios import generar_matriz, registrar_evaluacion
from apps.normativa.models import GrupoRequisito, Norma, Requisito
from apps.reportes import servicios
from apps.reportes.models import Reporte

pytestmark = pytest.mark.django_db
DIC = date(2026, 12, 1)


@pytest.fixture
def datos(escenario, pais):
    norma = Norma.objects.create(pais=pais, tipo="decreto", numero="255", nombre="Reglamento SST")
    grupo = GrupoRequisito.objects.create(nombre="Organismos paritarios")
    Requisito.objects.create(norma=norma, grupo=grupo, codigo="PAR-01", descripcion="Delegado de SST")
    Requisito.objects.create(norma=norma, grupo=grupo, codigo="PAR-02", descripcion="Política firmada")
    for empresa in (escenario.empresa_a, escenario.empresa_b):
        generar_matriz(empresa)
    fila = escenario.empresa_a.cumplimientos.get(requisito__codigo="PAR-01")
    registrar_evaluacion(fila, calificacion=NivelCalificacion.objects.get(codigo="no-cumple"), usuario=escenario.tecnico_a,
                         observaciones="Sin delegado elegido")
    return escenario


def test_informe_ejecutivo_pdf(datos):
    pdf = servicios.informe_ejecutivo_pdf(datos.empresa_a, DIC, date(2026, 12, 30))
    assert pdf.startswith(b"%PDF")
    import pypdf

    texto = "".join(p.extract_text() for p in pypdf.PdfReader(BytesIO(pdf)).pages)
    for esperado in ("Empresa A", "Diciembre 2026", "PAR-01", "Delegado de SST", "Requisitos que requieren atención"):
        assert esperado in texto
    assert "Empresa B" not in texto


def test_contexto_informe(datos):
    contexto = servicios.contexto_informe(datos.empresa_a, DIC, date(2026, 12, 30))
    assert contexto["porcentaje"] is not None and contexto["corte"] == date(2026, 12, 30)
    assert [f.requisito.codigo for f, _ in contexto["atencion"]] == ["PAR-01"]
    assert contexto["logo_partner"].startswith("file://") and contexto["logo_cliente"] is None
    noviembre = servicios.contexto_informe(datos.empresa_a, date(2026, 11, 1), date(2026, 12, 30))
    assert noviembre["corte"] == date(2026, 11, 30)


def test_matriz_y_cronograma_excel(datos):
    libro = load_workbook(BytesIO(servicios.matriz_xlsx(datos.empresa_a)))
    assert libro.sheetnames == ["Resumen", "Matriz"]
    hoja = libro["Matriz"]
    codigos = [hoja.cell(row=r, column=1).value for r in range(2, hoja.max_row + 1)]
    assert sorted(codigos) == ["PAR-01", "PAR-02"]
    estados = {hoja.cell(row=r, column=1).value: hoja.cell(row=r, column=7).value for r in range(2, hoja.max_row + 1)}
    assert estados == {"PAR-01": "No cumple", "PAR-02": "Sin evaluar"}
    assert hoja.auto_filter.ref and hoja.freeze_panes == "A2"
    libro = load_workbook(BytesIO(servicios.cronograma_xlsx(datos.empresa_a)))
    assert libro.sheetnames == ["Resumen", "Actividades"]


def test_generar_y_publicar(client, datos):
    e = datos
    client.force_login(e.tecnico_a)
    respuesta = client.post(reverse("reportes:generar", args=[e.empresa_a.pk]), {"tipo": "ejecutivo", "periodo": "2026-12-01"})
    assert respuesta.status_code == 302
    reporte = Reporte.objects.get()
    assert reporte.generado_por == e.tecnico_a and not reporte.publicado and reporte.nombre_archivo.endswith(".pdf")
    assert "empresa-a" in reporte.nombre_archivo and str(e.empresa_a.pk) in reporte.archivo.name
    assert mail.outbox == []  # un borrador no se envía

    # El cliente no ve ni descarga borradores.
    client.force_login(e.cliente_a)
    assert list(client.get(reverse("reportes:lista", args=[e.empresa_a.pk])).context["reportes"]) == []
    assert client.get(reverse("reportes:descargar", args=[e.empresa_a.pk, reporte.pk])).status_code == 404

    client.force_login(e.tecnico_a)
    client.post(reverse("reportes:publicar", args=[e.empresa_a.pk, reporte.pk]))
    reporte.refresh_from_db()
    assert reporte.publicado and reporte.notificados == 1
    assert [m.to for m in mail.outbox] == [[e.cliente_a.email]]
    assert "Nuevo informe disponible" in mail.outbox[0].subject

    client.force_login(e.cliente_a)
    respuesta = client.get(reverse("reportes:descargar", args=[e.empresa_a.pk, reporte.pk]))
    assert respuesta.status_code == 200 and b"".join(respuesta.streaming_content).startswith(b"%PDF")
    # Lo publicado no se elimina.
    client.force_login(e.tecnico_a)
    assert client.post(reverse("reportes:eliminar", args=[e.empresa_a.pk, reporte.pk])).status_code == 404


def test_permisos_y_aislamiento(client, datos):
    e = datos
    reporte = servicios.publicar(servicios.generar(e.empresa_b, Reporte.Tipo.MATRIZ, DIC))
    client.force_login(e.cliente_a)
    assert client.get(reverse("reportes:descargar", args=[e.empresa_a.pk, reporte.pk])).status_code == 404
    assert client.get(reverse("reportes:descargar", args=[e.empresa_b.pk, reporte.pk])).status_code == 404
    assert client.post(reverse("reportes:generar", args=[e.empresa_a.pk]), {"tipo": "matriz", "periodo": "2026-12-01"}).status_code == 403
    # El cliente sí descarga los Excel actuales de su empresa.
    respuesta = client.get(reverse("reportes:exportar", args=[e.empresa_a.pk, "matriz"]))
    assert respuesta.status_code == 200 and respuesta["Content-Type"] == servicios.XLSX
    assert client.get(reverse("reportes:exportar", args=[e.empresa_b.pk, "matriz"])).status_code == 404
    assert client.get(reverse("reportes:exportar", args=[e.empresa_a.pk, "otro"])).status_code == 404


def test_generacion_mensual_borradores_y_aviso_al_tecnico(datos, settings):
    settings.REPORTES_PUBLICAR_AUTOMATICO = False
    creados = servicios.generar_mensuales(hoy=date(2027, 1, 1))
    assert {r.empresa for r in creados} == {datos.empresa_a, datos.empresa_b}
    assert all(r.automatico and not r.publicado and r.periodo == DIC for r in creados)
    destinatarios = sorted(m.to[0] for m in mail.outbox)
    assert destinatarios == sorted([datos.tecnico_a.email, datos.tecnico_b.email])
    assert "para revisar" in mail.outbox[0].subject
    # No se duplican si la tarea corre dos veces.
    assert servicios.generar_mensuales(hoy=date(2027, 1, 1)) == []


def test_generacion_mensual_publicacion_automatica(datos, settings):
    settings.REPORTES_PUBLICAR_AUTOMATICO = True
    servicios.generar_mensuales(hoy=date(2027, 1, 1))
    assert Reporte.objects.filter(publicado=True).count() == 2
    assert sorted(m.to[0] for m in mail.outbox) == sorted([datos.cliente_a.email, datos.cliente_b.email])


def test_comando_y_programacion(datos):
    from django.conf import settings

    call_command("generar_informes", "--mes", "2026-11")
    assert Reporte.objects.filter(periodo=date(2026, 11, 1)).count() == 2
    assert settings.CELERY_BEAT_SCHEDULE["informes-mensuales"]["task"] == "reportes.generar_informes_mensuales"

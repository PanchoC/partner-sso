"""Pantallas de la matriz: aislamiento entre empresas, solo lectura del cliente y evidencias."""
import pytest
from django.core.files.uploadedfile import SimpleUploadedFile
from django.urls import reverse

from apps.cumplimiento.models import Evidencia, NivelCalificacion, PlanAccion
from apps.cumplimiento.servicios import generar_matriz
from apps.normativa.models import GrupoRequisito, Norma, Requisito

pytestmark = pytest.mark.django_db
PDF = b"%PDF-1.4\n1 0 obj<<>>endobj\ntrailer<<>>\n%%EOF"


@pytest.fixture
def matriz(escenario, pais):
    norma = Norma.objects.create(pais=pais, tipo="decreto", numero="255", nombre="Reglamento SST")
    grupo = GrupoRequisito.objects.create(nombre="General")
    Requisito.objects.create(norma=norma, grupo=grupo, codigo="POL", descripcion="Política de SST")
    for empresa in (escenario.empresa_a, escenario.empresa_b):
        generar_matriz(empresa)
    escenario.fila_a = escenario.empresa_a.cumplimientos.get()
    escenario.fila_b = escenario.empresa_b.cumplimientos.get()
    return escenario


def url(nombre, fila, *extra):
    return reverse(f"cumplimiento:{nombre}", args=[fila.empresa_id, *(extra or [fila.pk])])


def subir(client, fila, contenido=PDF, nombre="acta.pdf"):
    return client.post(url("subir_evidencia", fila), {"archivo": SimpleUploadedFile(nombre, contenido), "descripcion": "Acta"})


def evidencia_de(fila, usuario):
    return Evidencia.objects.create(
        cumplimiento=fila, archivo=SimpleUploadedFile("acta.pdf", PDF), nombre_original="acta.pdf", cargado_por=usuario
    )


# ------------------------------------------------------------------ Aislamiento


def test_cliente_ve_su_matriz_y_no_la_ajena(client, matriz):
    client.force_login(matriz.cliente_a)
    respuesta = client.get(reverse("cumplimiento:matriz", args=[matriz.empresa_a.pk]))
    assert respuesta.status_code == 200
    assert respuesta.context["tablero"]["global"].total == 1
    assert client.get(reverse("cumplimiento:matriz", args=[matriz.empresa_b.pk])).status_code == 404
    assert client.get(url("requisito", matriz.fila_b)).status_code == 404


def test_fila_ajena_no_se_abre_cambiando_la_empresa_de_la_url(client, matriz):
    """El técnico A no puede ver ni evaluar la fila de B poniendo su propia empresa en la URL."""
    client.force_login(matriz.tecnico_a)
    ruta = reverse("cumplimiento:requisito", args=[matriz.empresa_a.pk, matriz.fila_b.pk])
    assert client.get(ruta).status_code == 404
    ruta = reverse("cumplimiento:evaluar", args=[matriz.empresa_a.pk, matriz.fila_b.pk])
    assert client.post(ruta, {"calificacion": NivelCalificacion.objects.get(codigo="cumple").pk,
                              "fecha": "2026-01-01"}).status_code == 404
    matriz.fila_b.refresh_from_db()
    assert matriz.fila_b.calificacion is None


def test_evidencia_ajena_no_se_descarga(client, matriz):
    evidencia = evidencia_de(matriz.fila_b, matriz.tecnico_b)
    client.force_login(matriz.cliente_a)
    ruta = reverse("cumplimiento:descargar_evidencia", args=[matriz.empresa_a.pk, evidencia.pk])
    assert client.get(ruta).status_code == 404
    ruta = reverse("cumplimiento:descargar_evidencia", args=[matriz.empresa_b.pk, evidencia.pk])
    assert client.get(ruta).status_code == 404


def test_evidencia_sin_sesion_no_se_descarga(client, matriz):
    evidencia = evidencia_de(matriz.fila_a, matriz.tecnico_a)
    ruta = reverse("cumplimiento:descargar_evidencia", args=[matriz.empresa_a.pk, evidencia.pk])
    respuesta = client.get(ruta)
    assert respuesta.status_code == 302 and reverse("cuentas:login") in respuesta.url


def test_media_no_se_publica(client, matriz):
    evidencia = evidencia_de(matriz.fila_a, matriz.tecnico_a)
    client.force_login(matriz.cliente_a)
    assert client.get("/media/" + evidencia.archivo.name).status_code == 404


# ------------------------------------------------------------------ Solo lectura


def test_cliente_descarga_su_evidencia(client, matriz):
    evidencia = evidencia_de(matriz.fila_a, matriz.tecnico_a)
    client.force_login(matriz.cliente_a)
    respuesta = client.get(reverse("cumplimiento:descargar_evidencia", args=[matriz.empresa_a.pk, evidencia.pk]))
    assert respuesta.status_code == 200
    assert b"".join(respuesta.streaming_content) == PDF


def test_cliente_no_evalua_ni_carga_ni_actualiza(client, matriz):
    client.force_login(matriz.cliente_a)
    cumple = NivelCalificacion.objects.get(codigo="cumple")
    assert client.post(url("evaluar", matriz.fila_a), {"calificacion": cumple.pk, "fecha": "2026-01-01"}).status_code == 403
    assert subir(client, matriz.fila_a).status_code == 403
    assert client.post(url("crear_plan", matriz.fila_a), {"accion": "x"}).status_code == 403
    assert client.post(reverse("cumplimiento:actualizar", args=[matriz.empresa_a.pk])).status_code == 403
    matriz.fila_a.refresh_from_db()
    assert matriz.fila_a.calificacion is None
    assert not Evidencia.objects.exists() and not PlanAccion.objects.exists()


def test_cliente_no_ve_formularios(client, matriz):
    client.force_login(matriz.cliente_a)
    respuesta = client.get(url("requisito", matriz.fila_a))
    assert respuesta.context["puede_editar"] is False
    assert respuesta.context["puede_cargar"] is False
    assert b"Registrar evaluaci" not in respuesta.content


def test_cliente_carga_evidencias_solo_si_esta_habilitado(client, matriz):
    matriz.empresa_a.cliente_puede_cargar_evidencias = True
    matriz.empresa_a.save()
    client.force_login(matriz.cliente_a)
    assert subir(client, matriz.fila_a).status_code == 302
    assert Evidencia.objects.get().cargado_por == matriz.cliente_a
    # Sigue sin poder evaluar.
    cumple = NivelCalificacion.objects.get(codigo="cumple")
    assert client.post(url("evaluar", matriz.fila_a), {"calificacion": cumple.pk, "fecha": "2026-01-01"}).status_code == 403


# ------------------------------------------------------------------ Técnico


def test_tecnico_evalua_carga_y_planifica(client, matriz):
    client.force_login(matriz.tecnico_a)
    cumple = NivelCalificacion.objects.get(codigo="cumple-parcialmente")
    respuesta = client.post(url("evaluar", matriz.fila_a), {"calificacion": cumple.pk, "fecha": "2026-01-15",
                                                            "observaciones": "Falta una sede"})
    assert respuesta.status_code == 302
    matriz.fila_a.refresh_from_db()
    assert matriz.fila_a.calificacion == cumple and matriz.fila_a.evaluado_por == matriz.tecnico_a

    assert subir(client, matriz.fila_a).status_code == 302
    evidencia = Evidencia.objects.get()
    assert evidencia.nombre_original == "acta.pdf"
    assert evidencia.archivo.name.startswith(f"evidencias/{matriz.empresa_a.pk}/") and "acta" not in evidencia.archivo.name

    assert client.post(url("crear_plan", matriz.fila_a), {"accion": "Socializar política", "responsable": "RRHH"}).status_code == 302
    plan = PlanAccion.objects.get()
    client.post(reverse("cumplimiento:estado_plan", args=[matriz.empresa_a.pk, plan.pk]), {"estado": "cerrado"})
    plan.refresh_from_db()
    assert plan.estado == "cerrado" and plan.fecha_cierre is not None


def test_no_aplica_sin_justificacion_muestra_error(client, matriz):
    client.force_login(matriz.tecnico_a)
    no_aplica = NivelCalificacion.objects.get(codigo="no-aplica")
    respuesta = client.post(url("evaluar", matriz.fila_a), {"calificacion": no_aplica.pk, "fecha": "2026-01-15"})
    assert respuesta.status_code == 400
    assert "justificacion" in respuesta.context["form_evaluacion"].errors
    matriz.fila_a.refresh_from_db()
    assert matriz.fila_a.calificacion is None


@pytest.mark.parametrize("nombre", ["virus.exe", "macro.docm", "pagina.html"])
def test_evidencia_rechaza_tipos_no_permitidos(client, matriz, nombre):
    client.force_login(matriz.tecnico_a)
    respuesta = subir(client, matriz.fila_a, b"contenido", nombre)
    assert respuesta.status_code == 400
    assert not Evidencia.objects.exists()


def test_evidencia_rechaza_archivos_grandes(client, matriz, settings):
    settings.EVIDENCIA_TAMANO_MAXIMO_MB = 1
    client.force_login(matriz.tecnico_a)
    respuesta = subir(client, matriz.fila_a, b"0" * (1024 * 1024 + 1), "grande.pdf")
    assert respuesta.status_code == 400
    assert not Evidencia.objects.exists()


def test_filtros_de_la_matriz(client, matriz):
    client.force_login(matriz.tecnico_a)
    ruta = reverse("cumplimiento:matriz", args=[matriz.empresa_a.pk])
    assert client.get(ruta, {"estado": "sin-evaluar"}).context["total_filtrado"] == 1
    assert client.get(ruta, {"estado": "cumple"}).context["total_filtrado"] == 0
    respuesta = client.get(ruta, {"q": "polít"}, HTTP_HX_REQUEST="true", HTTP_HX_TARGET="tabla-matriz")
    assert respuesta.templates[0].name == "cumplimiento/_tabla.html"
    assert respuesta.context["total_filtrado"] == 1


def test_crear_sede_actualiza_la_matriz(client, matriz):
    Requisito.objects.create(
        norma=Norma.objects.get(), grupo=GrupoRequisito.objects.get(), codigo="RIE", descripcion="Riesgos",
        ambito=Requisito.Ambito.SEDE,
    )
    client.force_login(matriz.tecnico_a)
    client.post(reverse("empresas:sede_crear", args=[matriz.empresa_a.pk]),
                {"nombre": "Planta", "numero_trabajadores": 8, "activo": "on"})
    assert matriz.empresa_a.cumplimientos.filter(requisito__codigo="RIE", sede__nombre="Planta").exists()


def test_campos_de_fecha_usan_formato_del_navegador(client, matriz):
    """<input type="date"> exige AAAA-MM-DD; con el formato local quedaría vacío y no se podría enviar."""
    from django.utils import timezone

    client.force_login(matriz.tecnico_a)
    html = client.get(url("requisito", matriz.fila_a)).content.decode()
    assert f'value="{timezone.localdate():%Y-%m-%d}"' in html

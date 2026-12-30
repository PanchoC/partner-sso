"""Pantallas de proyectos: aislamiento, solo lectura del cliente, publicación de avances y adjuntos."""
from datetime import date, timedelta

import pytest
from django.core import mail
from django.core.files.uploadedfile import SimpleUploadedFile
from django.urls import reverse

from apps.cuentas.models import AccesoEmpresa
from apps.proyectos.models import Actividad, AdjuntoActividad, AvancePublicado, PlantillaActividad, PlantillaProyecto, Proyecto

pytestmark = pytest.mark.django_db
PDF = b"%PDF-1.4\n%%EOF"


@pytest.fixture
def proyectos(escenario):
    hoy = date.today()
    for empresa in (escenario.empresa_a, escenario.empresa_b):
        p = Proyecto.objects.create(empresa=empresa, nombre=f"Proyecto {empresa.razon_social}", fecha_inicio=hoy)
        Actividad.objects.create(proyecto=p, nombre="Diagnóstico", fecha_inicio=hoy, fecha_fin=hoy + timedelta(days=9))
    escenario.p_a = escenario.empresa_a.proyectos.get()
    escenario.p_b = escenario.empresa_b.proyectos.get()
    escenario.a_a = escenario.p_a.actividades.get()
    escenario.a_b = escenario.p_b.actividades.get()
    return escenario


def ruta(nombre, empresa_pk, *args):
    return reverse(f"proyectos:{nombre}", args=[empresa_pk, *args])


# ------------------------------------------------------------------ Aislamiento


def test_cliente_ve_su_cronograma_y_no_el_ajeno(client, proyectos):
    e = proyectos
    client.force_login(e.cliente_a)
    assert client.get(ruta("lista", e.empresa_a.pk)).status_code == 200
    respuesta = client.get(ruta("detalle", e.empresa_a.pk, e.p_a.pk))
    assert respuesta.status_code == 200 and respuesta.context["avance"].total == 1
    assert client.get(ruta("detalle", e.empresa_a.pk, e.p_a.pk) + "?vista=gantt").context["gantt"] is not None
    assert client.get(ruta("lista", e.empresa_b.pk)).status_code == 404
    assert client.get(ruta("detalle", e.empresa_b.pk, e.p_b.pk)).status_code == 404


def test_proyecto_o_actividad_ajenos_no_se_abren_cambiando_la_url(client, proyectos):
    e = proyectos
    client.force_login(e.tecnico_a)
    assert client.get(ruta("detalle", e.empresa_a.pk, e.p_b.pk)).status_code == 404
    assert client.get(ruta("actividad", e.empresa_a.pk, e.p_a.pk, e.a_b.pk)).status_code == 404
    assert client.post(ruta("actividad_avance", e.empresa_a.pk, e.p_a.pk, e.a_b.pk), {"avance": 100}).status_code == 404
    e.a_b.refresh_from_db()
    assert e.a_b.avance == 0


def test_adjunto_ajeno_no_se_descarga(client, proyectos):
    e = proyectos
    adjunto = AdjuntoActividad.objects.create(actividad=e.a_b, archivo=SimpleUploadedFile("x.pdf", PDF), nombre_original="x.pdf")
    client.force_login(e.cliente_a)
    assert client.get(ruta("descargar_adjunto", e.empresa_a.pk, adjunto.pk)).status_code == 404
    assert client.get(ruta("descargar_adjunto", e.empresa_b.pk, adjunto.pk)).status_code == 404


# ------------------------------------------------------------------ Solo lectura


def test_cliente_no_modifica_nada(client, proyectos):
    e = proyectos
    client.force_login(e.cliente_a)
    base = (e.empresa_a.pk, e.p_a.pk)
    assert client.get(ruta("crear", e.empresa_a.pk)).status_code == 403
    assert client.post(ruta("actividad_avance", *base, e.a_a.pk), {"avance": 100}).status_code == 403
    assert client.post(ruta("actividad_comentar", *base, e.a_a.pk), {"texto": "x"}).status_code == 403
    assert client.post(ruta("actividad_eliminar", *base, e.a_a.pk)).status_code == 403
    assert client.post(ruta("publicar", *base), {"resumen": "x"}).status_code == 403
    assert client.get(ruta("actividad_crear", *base)).status_code == 403
    e.a_a.refresh_from_db()
    assert e.a_a.avance == 0 and Actividad.objects.count() == 2 and not AvancePublicado.objects.exists()
    respuesta = client.get(ruta("actividad", *base, e.a_a.pk))
    assert respuesta.context["form"] is None and respuesta.context["form_comentario"] is None


# ------------------------------------------------------------------ Técnico


def test_tecnico_crea_proyecto_desde_plantilla(client, proyectos):
    e = proyectos
    plantilla = PlantillaProyecto.objects.create(nombre="Outsourcing", plan="outsourcing")
    PlantillaActividad.objects.create(plantilla=plantilla, fase="F", nombre="Auditoría", duracion_dias=7)
    client.force_login(e.tecnico_a)
    respuesta = client.post(ruta("crear", e.empresa_a.pk), {"plantilla": plantilla.pk, "fecha_inicio": "2027-01-04"})
    assert respuesta.status_code == 302
    nuevo = e.empresa_a.proyectos.get(nombre="Outsourcing")
    assert nuevo.actividades.get().fecha_fin == date(2027, 1, 10)


def test_tecnico_no_usa_plantilla_de_otro_plan(client, proyectos):
    e = proyectos
    otra = PlantillaProyecto.objects.create(nombre="Micro", plan="plan_integral")
    client.force_login(e.tecnico_a)
    respuesta = client.post(ruta("crear", e.empresa_a.pk), {"plantilla": otra.pk, "fecha_inicio": "2027-01-04"})
    assert respuesta.status_code == 200 and "plantilla" in respuesta.context["form"].errors


def test_tecnico_actualiza_comenta_adjunta_y_edita(client, proyectos):
    e = proyectos
    base = (e.empresa_a.pk, e.p_a.pk, e.a_a.pk)
    client.force_login(e.tecnico_a)
    assert client.post(ruta("actividad_avance", *base), {"avance": 100}).status_code == 302
    e.a_a.refresh_from_db()
    assert e.a_a.avance == 100 and e.a_a.fecha_completada is not None

    client.post(ruta("actividad_comentar", *base), {"texto": "Se entregó la matriz"})
    assert e.a_a.comentarios.get().autor == e.tecnico_a

    client.post(ruta("actividad_adjuntar", *base), {"archivo": SimpleUploadedFile("informe.pdf", PDF)})
    adjunto = e.a_a.adjuntos.get()
    assert adjunto.nombre_original == "informe.pdf" and "informe" not in adjunto.archivo.name
    assert client.post(ruta("actividad_adjuntar", *base), {"archivo": SimpleUploadedFile("x.exe", b"MZ")}).status_code == 400

    hoy = date.today()
    datos = {"fase": "F", "nombre": "Diagnóstico", "fecha_inicio": hoy, "fecha_fin": hoy - timedelta(days=1),
             "responsable": "tecnico", "avance": 50}
    respuesta = client.post(ruta("actividad_editar", *base), datos)
    assert respuesta.status_code == 400 and "fecha_fin" in respuesta.context["form"].errors


def test_publicar_avance_notifica_solo_a_usuarios_del_cliente(client, proyectos):
    e = proyectos
    # Un usuario con invitación pendiente (sin contraseña) y uno revocado no reciben correo.
    from apps.cuentas.models import Usuario

    pendiente = Usuario.objects.create_user(email="pendiente@empresa-a.com")
    AccesoEmpresa.objects.create(usuario=pendiente, empresa=e.empresa_a)
    revocado = Usuario.objects.create_user(email="revocado@empresa-a.com", password="Clave-Segura-2026")
    AccesoEmpresa.objects.create(usuario=revocado, empresa=e.empresa_a, activo=False)

    client.force_login(e.tecnico_a)
    respuesta = client.post(ruta("publicar", e.empresa_a.pk, e.p_a.pk), {"resumen": "Terminamos el diagnóstico."})
    assert respuesta.status_code == 302
    publicado = AvancePublicado.objects.get()
    assert publicado.notificados == 1 and publicado.publicado_por == e.tecnico_a
    assert [m.to for m in mail.outbox] == [[e.cliente_a.email]]
    assert "Terminamos el diagnóstico." in mail.outbox[0].body
    assert f"/empresas/{e.empresa_a.pk}/proyectos/{e.p_a.pk}/" in mail.outbox[0].body

    client.force_login(e.cliente_a)
    respuesta = client.get(ruta("detalle", e.empresa_a.pk, e.p_a.pk))
    assert list(respuesta.context["publicados"]) == [publicado]


def test_publicar_sin_resumen_no_publica(client, proyectos):
    client.force_login(proyectos.tecnico_a)
    client.post(ruta("publicar", proyectos.empresa_a.pk, proyectos.p_a.pk), {"resumen": ""})
    assert not AvancePublicado.objects.exists() and mail.outbox == []


def test_ficha_de_empresa_muestra_cronograma(client, proyectos):
    client.force_login(proyectos.cliente_a)
    respuesta = client.get(reverse("empresas:detalle", args=[proyectos.empresa_a.pk]))
    assert [p for p, _ in respuesta.context["proyectos"]] == [proyectos.p_a]


def test_selector_de_fecha_en_formato_del_navegador(client, proyectos):
    client.force_login(proyectos.tecnico_a)
    html = client.get(ruta("actividad", proyectos.empresa_a.pk, proyectos.p_a.pk, proyectos.a_a.pk)).content.decode()
    assert f'value="{proyectos.a_a.fecha_inicio:%Y-%m-%d}"' in html

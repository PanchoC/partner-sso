"""Cronogramas: generación desde plantilla, estados, avance real vs planificado, Gantt y alertas."""
from datetime import date, timedelta

import pytest
from django.conf import settings
from django.core import mail
from django.core.management import call_command

from apps.cumplimiento.models import NivelCalificacion
from apps.cumplimiento.servicios import generar_matriz, registrar_evaluacion
from apps.empresas.models import CentroTrabajo, Empresa
from apps.normativa.models import GrupoRequisito, Norma, Requisito
from apps.proyectos.models import Actividad, PlantillaActividad, PlantillaProyecto, Proyecto
from apps.proyectos.servicios import (
    alertas_por_tecnico,
    calcular_avance,
    crear_desde_plantilla,
    enviar_alertas,
    gantt,
    plantillas_para,
)

pytestmark = pytest.mark.django_db
HOY = date(2026, 6, 15)


@pytest.fixture
def catalogo(pais):
    norma = Norma.objects.create(pais=pais, tipo="decreto", numero="255", nombre="Reglamento SST")
    grupo = GrupoRequisito.objects.create(nombre="General")
    return {
        "plan": Requisito.objects.create(norma=norma, grupo=grupo, codigo="PLAN", descripcion="Plan", aplica_a="1-10"),
        "rhs": Requisito.objects.create(norma=norma, grupo=grupo, codigo="RHS", descripcion="RHS", aplica_a="mas-10",
                                        vigencia_meses=24),
        "comite": Requisito.objects.create(norma=norma, grupo=grupo, codigo="COM", descripcion="Comité",
                                           ambito="sede", organismo_paritario="comite"),
    }


@pytest.fixture
def plantilla(catalogo):
    p = PlantillaProyecto.objects.create(nombre="Outsourcing", plan=Empresa.Plan.OUTSOURCING)
    for orden, (nombre, dia, dur, req) in enumerate([
        ("Diagnóstico", 0, 10, None), ("Reglamento", 10, 20, catalogo["rhs"]),
        ("Plan microempresa", 0, 5, catalogo["plan"]), ("Comité", 15, 10, catalogo["comite"]),
    ]):
        PlantillaActividad.objects.create(plantilla=p, fase="F", nombre=nombre, dia_inicio=dia, duracion_dias=dur,
                                          requisito=req, orden=orden)
    return p


def actividad(proyecto, inicio, dias, avance=0, nombre="A"):
    return Actividad.objects.create(proyecto=proyecto, nombre=nombre, fecha_inicio=inicio,
                                    fecha_fin=inicio + timedelta(days=dias - 1), avance=avance)


# ------------------------------------------------------------------ Generación


def test_generar_cronograma_desde_plantilla(crear_empresa, plantilla):
    empresa = crear_empresa(trabajadores=1)
    CentroTrabajo.objects.create(empresa=empresa, nombre="Matriz", numero_trabajadores=30)  # delegado, no comité
    empresa.refresh_from_db()
    generar_matriz(empresa)

    proyecto, omitidas = crear_desde_plantilla(empresa=empresa, plantilla=plantilla, fecha_inicio=date(2026, 3, 2))
    nombres = list(proyecto.actividades.order_by("orden").values_list("nombre", flat=True))
    assert nombres == ["Diagnóstico", "Reglamento"]
    assert sorted(a.nombre for a in omitidas) == ["Comité", "Plan microempresa"]
    reglamento = proyecto.actividades.get(nombre="Reglamento")
    assert (reglamento.fecha_inicio, reglamento.fecha_fin) == (date(2026, 3, 12), date(2026, 3, 31))
    assert reglamento.requisito.codigo == "RHS"
    assert proyecto.nombre == "Outsourcing" and proyecto.fecha_fin == date(2026, 3, 31)


def test_plantillas_segun_plan_y_tamano(crear_empresa, plantilla):
    micro = PlantillaProyecto.objects.create(nombre="Micro", plan=Empresa.Plan.PLAN_INTEGRAL, categoria="1-10")
    empresa = crear_empresa(trabajadores=5, plan=Empresa.Plan.PLAN_INTEGRAL)
    assert list(plantillas_para(empresa)) == [micro]
    grande = crear_empresa(trabajadores=50, plan=Empresa.Plan.PLAN_INTEGRAL)
    assert list(plantillas_para(grande)) == []
    assert list(plantillas_para(crear_empresa(trabajadores=50))) == [plantilla]


def test_cargar_plantillas_iniciales(pais):
    call_command("cargar_catalogos")
    call_command("cargar_normativa")
    call_command("cargar_plantillas")
    call_command("cargar_plantillas")
    assert PlantillaProyecto.objects.count() == 3
    outsourcing = PlantillaProyecto.objects.get(plan="outsourcing")
    assert outsourcing.duracion_dias == 90
    assert not outsourcing.actividades.filter(requisito__isnull=True).exclude(
        nombre__in=["Auditoría inicial de cumplimiento legal", "Auditoría de cierre e informe ejecutivo para gerencia"]
    ).exists(), "Todas las actividades técnicas deben quedar vinculadas a su requisito"


# ------------------------------------------------------------------ Estados y avance


def test_estado_de_actividad(crear_empresa):
    proyecto = Proyecto.objects.create(empresa=crear_empresa(), nombre="P", fecha_inicio=date(2026, 6, 1))
    futura = actividad(proyecto, date(2026, 6, 20), 5)
    en_curso = actividad(proyecto, date(2026, 6, 10), 10)
    adelantada = actividad(proyecto, date(2026, 6, 20), 5, avance=10)
    atrasada = actividad(proyecto, date(2026, 6, 1), 5, avance=80)
    completada = actividad(proyecto, date(2026, 6, 1), 5, avance=100)
    assert futura.estado_en(HOY) == "pendiente"
    assert en_curso.estado_en(HOY) == "en_curso"
    assert adelantada.estado_en(HOY) == "en_curso"
    assert atrasada.estado_en(HOY) == "atrasada"
    assert completada.estado_en(HOY) == "completada"


def test_fecha_completada_automatica(crear_empresa):
    proyecto = Proyecto.objects.create(empresa=crear_empresa(), nombre="P", fecha_inicio=date(2026, 6, 1))
    a = actividad(proyecto, date(2026, 6, 1), 5, avance=100)
    assert a.fecha_completada is not None
    a.avance = 90
    a.save()
    assert a.fecha_completada is None


def test_avance_ponderado_real_y_planificado(crear_empresa):
    proyecto = Proyecto.objects.create(empresa=crear_empresa(), nombre="P", fecha_inicio=date(2026, 6, 1))
    # 10 días, terminada al 100 %; 20 días (6/06 a 25/06), 25 % de avance; HOY = 15/06 → 10 de 20 días = 50 % planificado
    actividad(proyecto, date(2026, 6, 1), 10, avance=100)
    actividad(proyecto, date(2026, 6, 6), 20, avance=25)
    avance = calcular_avance(proyecto.actividades.all(), HOY)
    assert avance.real == round((100 * 10 + 25 * 20) / 30)  # 50
    assert avance.planificado == round((100 * 10 + 50 * 20) / 30)  # 67
    assert avance.diferencia == -17
    assert (avance.completadas, avance.en_curso, avance.total) == (1, 1, 2)


def test_proyecto_sin_actividades():
    avance = calcular_avance([], HOY)
    assert (avance.real, avance.planificado, avance.total) == (0, 0, 0)


def test_gantt_posiciones(crear_empresa):
    proyecto = Proyecto.objects.create(empresa=crear_empresa(), nombre="P", fecha_inicio=date(2026, 6, 1))
    actividad(proyecto, date(2026, 6, 1), 10)
    actividad(proyecto, date(2026, 6, 11), 10)
    datos = gantt(proyecto, proyecto.actividades.order_by("fecha_inicio"), HOY)
    assert [(f["izquierda"], f["ancho"]) for f in datos["filas"]] == [(0, 50), (50, 50)]
    assert datos["hoy"] == 70  # 15/06 es el día 14 de 20
    assert [m["fecha"].month for m in datos["meses"]] == [6]


def test_gantt_varios_meses(crear_empresa):
    proyecto = Proyecto.objects.create(empresa=crear_empresa(), nombre="P", fecha_inicio=date(2026, 1, 20))
    actividad(proyecto, date(2026, 1, 20), 60)
    datos = gantt(proyecto, proyecto.actividades.all(), HOY)
    assert [m["fecha"].month for m in datos["meses"]] == [1, 2, 3]
    assert datos["hoy"] is None  # hoy queda fuera del proyecto
    assert round(sum(m["ancho"] for m in datos["meses"])) == 100


# ------------------------------------------------------------------ Alertas


@pytest.fixture
def alertas(escenario, catalogo):
    e = escenario
    hoy = date.today()
    p_a = Proyecto.objects.create(empresa=e.empresa_a, nombre="Proyecto A", fecha_inicio=hoy - timedelta(days=30))
    p_b = Proyecto.objects.create(empresa=e.empresa_b, nombre="Proyecto B", fecha_inicio=hoy - timedelta(days=30))
    actividad(p_a, hoy - timedelta(days=20), 10, avance=40, nombre="Atrasada A")
    actividad(p_a, hoy - timedelta(days=5), 7, avance=10, nombre="Por vencer A")       # vence en 1 día
    actividad(p_a, hoy - timedelta(days=20), 10, avance=100, nombre="Completada A")
    actividad(p_a, hoy, 30, nombre="Lejana A")
    actividad(p_b, hoy - timedelta(days=20), 10, nombre="Atrasada B")
    suspendido = Proyecto.objects.create(empresa=e.empresa_a, nombre="Suspendido", fecha_inicio=hoy - timedelta(days=30),
                                         estado=Proyecto.Estado.SUSPENDIDO)
    actividad(suspendido, hoy - timedelta(days=20), 5, nombre="De proyecto suspendido")

    # Requisito vencido en la empresa A
    e.empresa_a.numero_trabajadores = 30
    e.empresa_a.save()
    generar_matriz(e.empresa_a)
    fila = e.empresa_a.cumplimientos.get(requisito__codigo="RHS")
    registrar_evaluacion(fila, calificacion=NivelCalificacion.objects.get(codigo="cumple"), usuario=e.tecnico_a,
                         fecha=hoy - timedelta(days=800))
    return e


def test_alertas_agrupadas_por_tecnico(alertas):
    resultado = alertas_por_tecnico()
    a = resultado[alertas.tecnico_a]
    assert [x.nombre for x in a["atrasadas"]] == ["Atrasada A"]
    assert [x.nombre for x in a["por_vencer"]] == ["Por vencer A"]
    assert [c.requisito.codigo for c in a["requisitos_vencidos"]] == ["RHS"]
    assert [x.nombre for x in resultado[alertas.tecnico_b]["atrasadas"]] == ["Atrasada B"]


def test_enviar_alertas_un_correo_por_tecnico(alertas):
    assert enviar_alertas() == 2
    por_destinatario = {m.to[0]: m for m in mail.outbox}
    assert set(por_destinatario) == {alertas.tecnico_a.email, alertas.tecnico_b.email}
    cuerpo_a = por_destinatario[alertas.tecnico_a.email].body
    assert "Atrasada A" in cuerpo_a and "Por vencer A" in cuerpo_a and "RHS" in cuerpo_a
    for ajeno in ("Atrasada B", "Completada A", "Lejana A", "De proyecto suspendido"):
        assert ajeno not in cuerpo_a
    assert "Atrasada A" not in por_destinatario[alertas.tecnico_b.email].body


def test_sin_pendientes_no_se_envia_nada(escenario):
    assert enviar_alertas() == 0
    assert mail.outbox == []


def test_comando_y_programacion_diaria(alertas):
    call_command("enviar_alertas")
    assert len(mail.outbox) == 2
    programa = settings.CELERY_BEAT_SCHEDULE["alertas-diarias"]
    assert programa["task"] == "proyectos.enviar_alertas_diarias"
    from apps.proyectos.tasks import enviar_alertas_diarias

    mail.outbox.clear()
    assert enviar_alertas_diarias() == 2

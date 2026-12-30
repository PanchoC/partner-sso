"""Tableros: tendencia mensual reconstruida, cartera, carga por técnico, gráfico SVG y permisos."""
from datetime import date, timedelta
from decimal import Decimal

import pytest
from django.urls import reverse
from django.utils import timezone

from apps.cumplimiento.models import NivelCalificacion
from apps.cumplimiento.servicios import calcular, filas_de, generar_matriz, registrar_evaluacion
from apps.normativa.models import GrupoRequisito, Norma, Requisito
from apps.proyectos.models import Actividad, Proyecto
from apps.tableros import graficos
from apps.tableros.servicios import cartera, carga_por_tecnico, cortes_mensuales, indicadores, serie_mensual, variacion
from apps.empresas.models import Empresa

pytestmark = pytest.mark.django_db


@pytest.fixture
def niveles():
    return {n.codigo: n for n in NivelCalificacion.objects.all()}


@pytest.fixture
def con_matriz(escenario, pais):
    norma = Norma.objects.create(pais=pais, tipo="decreto", numero="255", nombre="Reglamento SST")
    grupo = GrupoRequisito.objects.create(nombre="General")
    Requisito.objects.create(norma=norma, grupo=grupo, codigo="A", descripcion="A", peso=3, vigencia_meses=6)
    Requisito.objects.create(norma=norma, grupo=grupo, codigo="B", descripcion="B", peso=1)
    for empresa in (escenario.empresa_a, escenario.empresa_b):
        generar_matriz(empresa)
    return escenario


def evaluar(empresa, codigo, nivel, usuario, fecha):
    fila = empresa.cumplimientos.get(requisito__codigo=codigo)
    return registrar_evaluacion(fila, calificacion=nivel, usuario=usuario, fecha=fecha)


def test_cortes_mensuales():
    cortes = cortes_mensuales(date(2026, 3, 10), 4)
    assert cortes == [date(2025, 12, 31), date(2026, 1, 31), date(2026, 2, 28), date(2026, 3, 10)]


def test_serie_mensual_reconstruye_el_historial(con_matriz, niveles):
    e = con_matriz
    hoy = timezone.localdate()
    hace = lambda dias: hoy - timedelta(days=dias)  # noqa: E731
    evaluar(e.empresa_a, "B", niveles["no-cumple"], e.tecnico_a, hace(95))
    evaluar(e.empresa_a, "B", niveles["cumple"], e.tecnico_a, hace(35))
    evaluar(e.empresa_a, "A", niveles["cumple-parcialmente"], e.tecnico_a, hace(3))
    serie = serie_mensual(e.empresa_a, 6, hoy)
    valores = dict(serie)
    assert len(serie) == 6 and serie[-1][0] == hoy
    # Antes de la primera evaluación no hay dato.
    assert serie[0][1] is None
    # El último punto coincide con la matriz actual: (80×3 + 100×1) / 400 = 85,0
    assert serie[-1][1] == Decimal("85.0") == calcular(filas_de(e.empresa_a)).porcentaje
    corte_b_cumple = [c for c in valores if hace(35) <= c < hace(3)]
    if corte_b_cumple:  # entre ambas evaluaciones: solo B cumple → 100 / 400
        assert valores[corte_b_cumple[0]] == Decimal("25.0")


def test_serie_considera_vencimientos_y_no_aplica(con_matriz, niveles):
    e = con_matriz
    hoy = timezone.localdate()
    evaluar(e.empresa_a, "A", niveles["cumple"], e.tecnico_a, hoy - timedelta(days=200))  # vigencia 6 meses: vencido
    fila_b = e.empresa_a.cumplimientos.get(requisito__codigo="B")
    registrar_evaluacion(fila_b, calificacion=niveles["no-aplica"], usuario=e.tecnico_a, justificacion="x",
                         fecha=hoy - timedelta(days=200))
    serie = serie_mensual(e.empresa_a, 8, hoy)
    assert serie[-1][1] == Decimal("0.0") == calcular(filas_de(e.empresa_a)).porcentaje
    # Hace unos 4 meses, A aún estaba vigente y B no contaba: 100 %.
    assert Decimal("100.0") in [v for _, v in serie]


def test_variacion():
    assert variacion([(date(2026, 1, 31), Decimal("20")), (date(2026, 2, 28), Decimal("32.5"))]) == Decimal("12.5")
    assert variacion([(date(2026, 1, 31), None), (date(2026, 2, 28), Decimal("32.5"))]) is None


def test_cartera_indicadores_y_carga(con_matriz, niveles):
    e = con_matriz
    hoy = timezone.localdate()
    evaluar(e.empresa_a, "A", niveles["cumple"], e.tecnico_a, hoy)
    proyecto = Proyecto.objects.create(empresa=e.empresa_b, nombre="P", fecha_inicio=hoy - timedelta(days=20))
    Actividad.objects.create(proyecto=proyecto, nombre="Atrasada", fecha_inicio=hoy - timedelta(days=20),
                             fecha_fin=hoy - timedelta(days=5))
    filas = cartera(Empresa.objects.all())
    por_empresa = {f.empresa: f for f in filas}
    assert por_empresa[e.empresa_a].cumplimiento.porcentaje == Decimal("75.0")
    assert por_empresa[e.empresa_b].cumplimiento.porcentaje == Decimal("0.0")
    assert por_empresa[e.empresa_b].atrasadas == 1 and por_empresa[e.empresa_a].avance is None
    ind = indicadores(filas)
    assert ind["empresas"] == 2 and ind["promedio"] == Decimal("37.5") and ind["atrasadas"] == 1
    assert {d["rango"].nombre: d["cantidad"] for d in ind["distribucion"]} == {
        "Cumple": 0, "Cumple parcialmente": 0, "Por mejorar": 1, "No cumple": 1,
    }
    carga = {c["tecnico"]: c for c in carga_por_tecnico(filas)}
    assert carga[e.tecnico_b]["atrasadas"] == 1 and carga[e.tecnico_a]["empresas"] == 1


def test_grafico_svg():
    serie = [(date(2026, 1, 31), None), (date(2026, 2, 28), Decimal("20")), (date(2026, 3, 31), Decimal("45.5"))]
    svg = graficos.linea_tendencia(serie, umbrales=[(Decimal("80"), "Cumple parcialmente")])
    assert svg.startswith("<svg") and "</svg>" in svg
    assert "<title>mar 26: 45,5 %</title>" in svg
    assert "Cumple parcialmente 80 %" in svg and 'stroke-dasharray="6 4"' in svg
    assert svg.count('r="4"') == 2  # sin punto para el mes sin dato
    vacio = graficos.linea_tendencia([(date(2026, 1, 31), None)])
    assert "Aún no hay evaluaciones" in vacio


# ------------------------------------------------------------------ Vistas


def test_tablero_de_consultora_solo_personal(client, con_matriz):
    e = con_matriz
    client.force_login(e.cliente_a)
    assert client.get(reverse("tableros:consultora")).status_code == 403

    client.force_login(e.tecnico_a)
    respuesta = client.get(reverse("tableros:consultora"))
    assert [f.empresa for f in respuesta.context["filas"]] == [e.empresa_a]
    assert respuesta.context["carga"] is None  # la carga por técnico es solo para el superadministrador

    client.force_login(e.admin)
    respuesta = client.get(reverse("tableros:consultora"), {"tecnico": e.tecnico_b.pk})
    assert [f.empresa for f in respuesta.context["filas"]] == [e.empresa_b]
    assert respuesta.context["carga"] is not None


def test_tablero_excluye_empresas_inactivas(client, con_matriz):
    con_matriz.empresa_b.estado = Empresa.Estado.FINALIZADO
    con_matriz.empresa_b.save()
    client.force_login(con_matriz.admin)
    respuesta = client.get(reverse("tableros:consultora"))
    assert [f.empresa for f in respuesta.context["filas"]] == [con_matriz.empresa_a]


def test_tablero_de_empresa_y_aislamiento(client, con_matriz):
    e = con_matriz
    client.force_login(e.cliente_a)
    respuesta = client.get(reverse("tableros:empresa", args=[e.empresa_a.pk]))
    assert respuesta.status_code == 200 and "<svg" in respuesta.content.decode()
    assert client.get(reverse("tableros:empresa", args=[e.empresa_b.pk])).status_code == 404


def test_inicio_lleva_a_cada_tablero(client, con_matriz):
    client.force_login(con_matriz.tecnico_a)
    assert client.get(reverse("nucleo:inicio")).url == reverse("tableros:consultora")
    client.force_login(con_matriz.cliente_a)
    assert client.get(reverse("nucleo:inicio")).url == reverse("tableros:empresa", args=[con_matriz.empresa_a.pk])

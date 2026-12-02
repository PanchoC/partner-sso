"""Matriz de cumplimiento: aplicabilidad, generación, cálculo, vencimientos y evaluación."""
from datetime import date, timedelta
from decimal import Decimal

import pytest
from django.core.exceptions import ValidationError
from django.utils import timezone

from apps.cumplimiento.models import Cumplimiento, Evaluacion, NivelCalificacion, RangoSemaforo
from apps.cumplimiento.servicios import calcular, filas_de, generar_matriz, registrar_evaluacion, sumar_meses, tablero
from apps.empresas.models import CentroTrabajo, Empresa
from apps.normativa.models import GrupoRequisito, Norma, ReglaOrganismoParitario, Requisito
from apps.nucleo.models import Pais, Sector

pytestmark = pytest.mark.django_db
A, E, S = Requisito.AplicaA, Requisito.Ambito, Requisito


@pytest.fixture
def niveles():
    return {n.codigo: n for n in NivelCalificacion.objects.all()}


@pytest.fixture
def catalogo(pais):
    norma = Norma.objects.create(pais=pais, tipo=Norma.Tipo.DECRETO, numero="255", nombre="Reglamento SST")
    grupo = GrupoRequisito.objects.create(nombre="General")

    def req(codigo, **campos):
        return Requisito.objects.create(norma=norma, grupo=grupo, codigo=codigo, descripcion=codigo, **campos)

    return {
        "norma": norma,
        "plan": req("PLAN", aplica_a=A.HASTA_10, peso=3),
        "rhs": req("RHS", aplica_a=A.MAS_DE_10, peso=3, vigencia_meses=24),
        "politica": req("POL", peso=1),
        "riesgos": req("RIE", ambito=E.SEDE, peso=2),
        "delegado": req("DEL", ambito=E.SEDE, organismo_paritario="delegado"),
        "comite": req("COM", ambito=E.SEDE, organismo_paritario="comite"),
        "alto": req("ALTO", nivel_riesgo=S.NivelRiesgo.ALTO),
    }


def codigos(empresa, sede=None):
    filas = empresa.cumplimientos.filter(aplica=True)
    if sede is not None:
        filas = filas.filter(sede=sede)
    return sorted(filas.values_list("requisito__codigo", flat=True))


# ------------------------------------------------------------------ Escala


def test_escala_y_semaforo_iniciales(niveles):
    assert {k: (n.valor, n.cuenta_en_calculo) for k, n in niveles.items()} == {
        "cumple": (100, True), "cumple-parcialmente": (80, True), "por-mejorar": (50, True),
        "no-cumple": (0, True), "no-aplica": (0, False),
    }
    assert niveles["no-aplica"].requiere_justificacion
    assert RangoSemaforo.para(Decimal("100")).nombre == "Cumple"
    assert RangoSemaforo.para(Decimal("99.9")).nombre == "Cumple parcialmente"
    assert RangoSemaforo.para(Decimal("80")).nombre == "Cumple parcialmente"
    assert RangoSemaforo.para(Decimal("79.9")).nombre == "Por mejorar"
    assert RangoSemaforo.para(Decimal("50")).nombre == "Por mejorar"
    assert RangoSemaforo.para(Decimal("49.9")).nombre == "No cumple"
    assert RangoSemaforo.para(None) is None


# ------------------------------------------------------------------ Generación


def test_microempresa_sin_sedes(crear_empresa, catalogo):
    empresa = crear_empresa(trabajadores=5)
    generar_matriz(empresa)
    assert codigos(empresa) == ["PLAN", "POL"]


def test_requisitos_por_sede_y_organismo(crear_empresa, catalogo):
    empresa = crear_empresa(trabajadores=1)
    quito = CentroTrabajo.objects.create(empresa=empresa, nombre="Quito", numero_trabajadores=20)
    obra = CentroTrabajo.objects.create(empresa=empresa, nombre="Obra", numero_trabajadores=60)
    empresa.refresh_from_db()
    generar_matriz(empresa)
    assert codigos(empresa, quito) == ["DEL", "RIE"]
    assert codigos(empresa, obra) == ["COM", "RIE"]
    assert sorted(empresa.cumplimientos.filter(sede__isnull=True).values_list("requisito__codigo", flat=True)) == [
        "POL", "RHS",
    ]


def test_filtros_por_riesgo_sector_y_pais(crear_empresa, catalogo):
    construccion = Sector.objects.create(nombre="Construcción")
    Requisito.objects.create(
        norma=catalogo["norma"], grupo=catalogo["rhs"].grupo, codigo="OBRA", descripcion="x", sector=construccion
    )
    otra_norma = Norma.objects.create(
        pais=Pais.objects.create(codigo="PE", nombre="Perú"), tipo="decreto", numero="1", nombre="x"
    )
    Requisito.objects.create(norma=otra_norma, grupo=catalogo["rhs"].grupo, codigo="PERU", descripcion="x")

    empresa = crear_empresa(trabajadores=5, nivel_riesgo=Empresa.NivelRiesgo.ALTO, sector=construccion)
    generar_matriz(empresa)
    assert codigos(empresa) == ["ALTO", "OBRA", "PLAN", "POL"]


def test_norma_no_vigente_o_requisito_inactivo_no_aplica(crear_empresa, catalogo):
    catalogo["politica"].activo = False
    catalogo["politica"].save()
    empresa = crear_empresa(trabajadores=5)
    generar_matriz(empresa)
    assert codigos(empresa) == ["PLAN"]
    catalogo["norma"].vigente = False
    catalogo["norma"].save()
    generar_matriz(empresa)
    assert codigos(empresa) == []


def test_generar_es_idempotente_y_conserva_historial(crear_empresa, catalogo, niveles, crear_usuario):
    empresa = crear_empresa(trabajadores=5)
    assert generar_matriz(empresa)["creados"] == 2
    assert generar_matriz(empresa) == {"creados": 0, "reactivados": 0, "desactivados": 0}

    plan = empresa.cumplimientos.get(requisito__codigo="PLAN")
    registrar_evaluacion(plan, calificacion=niveles["cumple"], usuario=crear_usuario("t@p.com", "tecnico"))

    # La empresa crece a más de 10: el plan deja de aplicar pero no se borra.
    CentroTrabajo.objects.create(empresa=empresa, nombre="Matriz", numero_trabajadores=25)
    empresa.refresh_from_db()
    resultado = generar_matriz(empresa)
    assert resultado["desactivados"] == 1
    plan.refresh_from_db()
    assert plan.aplica is False and plan.calificacion == niveles["cumple"]
    assert codigos(empresa) == ["DEL", "POL", "RHS", "RIE"]

    # Vuelve a ser microempresa: la fila se reactiva con su historial.
    CentroTrabajo.objects.filter(empresa=empresa).update(numero_trabajadores=4)
    empresa.recalcular_trabajadores()
    assert generar_matriz(empresa)["reactivados"] == 1
    assert plan.evaluaciones.count() == 1


def test_reglas_paritarias_del_catalogo(crear_empresa, catalogo, pais):
    ReglaOrganismoParitario.objects.create(pais=pais, organismo="participacion", minimo_trabajadores=1)
    ReglaOrganismoParitario.objects.create(pais=pais, organismo="delegado", minimo_trabajadores=15)
    ReglaOrganismoParitario.objects.create(pais=pais, organismo="comite", minimo_trabajadores=40)
    empresa = crear_empresa()
    sede = CentroTrabajo.objects.create(empresa=empresa, nombre="S", numero_trabajadores=12)
    assert sede.organismo_paritario == "participacion"
    sede.numero_trabajadores = 45
    assert sede.organismo_paritario == "comite"


# ------------------------------------------------------------------ Cálculo


def _evaluar(empresa, codigo, nivel, usuario, **extra):
    fila = empresa.cumplimientos.get(requisito__codigo=codigo, sede__isnull=True)
    return registrar_evaluacion(fila, calificacion=nivel, usuario=usuario, **extra)


def test_calculo_ponderado(crear_empresa, catalogo, niveles, crear_usuario):
    tecnico = crear_usuario("t@p.com", "tecnico")
    empresa = crear_empresa(trabajadores=5)
    generar_matriz(empresa)
    # PLAN peso 3 cumple parcialmente (80) + POL peso 1 por mejorar (50) = (240 + 50) / 400 = 72.5
    _evaluar(empresa, "PLAN", niveles["cumple-parcialmente"], tecnico)
    _evaluar(empresa, "POL", niveles["por-mejorar"], tecnico)
    resumen = calcular(filas_de(empresa))
    assert resumen.porcentaje == Decimal("72.5")
    assert resumen.semaforo.nombre == "Por mejorar"
    assert (resumen.total, resumen.evaluados, resumen.sin_evaluar) == (2, 2, 0)


def test_sin_evaluar_cuenta_cero_y_no_aplica_se_excluye(crear_empresa, catalogo, niveles, crear_usuario):
    tecnico = crear_usuario("t@p.com", "tecnico")
    empresa = crear_empresa(trabajadores=5)
    generar_matriz(empresa)
    _evaluar(empresa, "POL", niveles["cumple"], tecnico)
    assert calcular(filas_de(empresa)).porcentaje == Decimal("25.0")  # 100 / (300 + 100)

    _evaluar(empresa, "PLAN", niveles["no-aplica"], tecnico, justificacion="Motivo")
    resumen = calcular(filas_de(empresa))
    assert resumen.porcentaje == Decimal("100.0")
    assert resumen.no_aplica == 1
    assert resumen.semaforo.nombre == "Cumple"


def test_todo_no_aplica_no_tiene_porcentaje(crear_empresa, catalogo, niveles, crear_usuario):
    tecnico = crear_usuario("t@p.com", "tecnico")
    empresa = crear_empresa(trabajadores=5)
    generar_matriz(empresa)
    _evaluar(empresa, "PLAN", niveles["no-aplica"], tecnico, justificacion="x")
    _evaluar(empresa, "POL", niveles["no-aplica"], tecnico, justificacion="x")
    resumen = calcular(filas_de(empresa))
    assert resumen.porcentaje is None and resumen.semaforo is None


def test_tablero_por_sede_incluye_requisitos_de_empresa(crear_empresa, catalogo, niveles, crear_usuario):
    tecnico = crear_usuario("t@p.com", "tecnico")
    empresa = crear_empresa()
    quito = CentroTrabajo.objects.create(empresa=empresa, nombre="Quito", numero_trabajadores=20)
    CentroTrabajo.objects.create(empresa=empresa, nombre="Obra", numero_trabajadores=60)
    empresa.refresh_from_db()
    generar_matriz(empresa)
    registrar_evaluacion(empresa.cumplimientos.get(requisito__codigo="RIE", sede=quito),
                         calificacion=niveles["cumple"], usuario=tecnico)
    datos = tablero(empresa)
    quito_resumen = next(r for r in datos["por_sede"] if r.nombre == "Quito")
    # Quito: RIE (2) + DEL (1) + empresa: RHS (3) + POL (1) = 7 → 200 / 700
    assert quito_resumen.total == 4
    assert quito_resumen.porcentaje == Decimal("28.6")
    assert datos["global"].total == 6


# ------------------------------------------------------------------ Vencimientos


def test_sumar_meses():
    assert sumar_meses(date(2024, 1, 31), 1) == date(2024, 2, 29)
    assert sumar_meses(date(2024, 11, 15), 24) == date(2026, 11, 15)
    assert sumar_meses(date(2024, 12, 1), 1) == date(2025, 1, 1)


def test_vencimiento_y_vencido_cuenta_cero(crear_empresa, catalogo, niveles, crear_usuario):
    tecnico = crear_usuario("t@p.com", "tecnico")
    empresa = crear_empresa(trabajadores=30)
    generar_matriz(empresa)
    hoy = timezone.localdate()
    fila = _evaluar(empresa, "RHS", niveles["cumple"], tecnico, fecha=hoy - timedelta(days=30))
    assert fila.vence_el == sumar_meses(hoy - timedelta(days=30), 24)
    assert not fila.vencido and fila.valor_efectivo == 100

    fila = _evaluar(empresa, "RHS", niveles["cumple"], tecnico, fecha=sumar_meses(hoy, -25))
    assert fila.vencido and fila.valor_efectivo == 0 and fila.estado_texto == "Vencido"
    assert calcular(filas_de(empresa)).vencidos == 1

    fila = _evaluar(empresa, "RHS", niveles["cumple"], tecnico, fecha=sumar_meses(hoy, -24) + timedelta(days=10))
    assert fila.por_vencer and not fila.vencido


def test_cumple_parcialmente_no_genera_vencimiento(crear_empresa, catalogo, niveles, crear_usuario):
    empresa = crear_empresa(trabajadores=30)
    generar_matriz(empresa)
    fila = _evaluar(empresa, "RHS", niveles["cumple-parcialmente"], crear_usuario("t@p.com", "tecnico"))
    assert fila.vence_el is None


# ------------------------------------------------------------------ Evaluación


def test_no_aplica_exige_justificacion(crear_empresa, catalogo, niveles, crear_usuario):
    empresa = crear_empresa(trabajadores=5)
    generar_matriz(empresa)
    with pytest.raises(ValidationError):
        _evaluar(empresa, "PLAN", niveles["no-aplica"], crear_usuario("t@p.com", "tecnico"))


def test_fecha_futura_no_permitida(crear_empresa, catalogo, niveles, crear_usuario):
    empresa = crear_empresa(trabajadores=5)
    generar_matriz(empresa)
    with pytest.raises(ValidationError):
        _evaluar(empresa, "PLAN", niveles["cumple"], crear_usuario("t@p.com", "tecnico"),
                 fecha=timezone.localdate() + timedelta(days=1))


def test_historial_de_evaluaciones(crear_empresa, catalogo, niveles, crear_usuario):
    tecnico = crear_usuario("t@p.com", "tecnico")
    empresa = crear_empresa(trabajadores=5)
    generar_matriz(empresa)
    _evaluar(empresa, "PLAN", niveles["no-cumple"], tecnico, fecha=timezone.localdate() - timedelta(days=60))
    fila = _evaluar(empresa, "PLAN", niveles["cumple"], tecnico, observaciones="Registrado en SUT")
    assert fila.calificacion == niveles["cumple"] and fila.evaluado_por == tecnico
    assert list(Evaluacion.objects.filter(cumplimiento=fila).values_list("calificacion__codigo", flat=True)) == [
        "cumple", "no-cumple",
    ]


def test_una_fila_por_requisito_y_sede(crear_empresa, catalogo):
    from django.db import IntegrityError, transaction

    empresa = crear_empresa(trabajadores=5)
    generar_matriz(empresa)
    with pytest.raises(IntegrityError), transaction.atomic():
        Cumplimiento.objects.create(empresa=empresa, requisito=catalogo["plan"])

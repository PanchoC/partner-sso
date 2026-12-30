"""Indicadores de los tableros: tendencia mensual, cartera de empresas y carga por técnico."""
import calendar
from collections import defaultdict
from dataclasses import dataclass
from datetime import date
from decimal import ROUND_HALF_UP, Decimal

from django.utils import timezone

from apps.cumplimiento.models import Cumplimiento, Evaluacion, RangoSemaforo
from apps.cumplimiento.servicios import Resumen, calcular, sumar_meses
from apps.proyectos.models import Actividad, Proyecto
from apps.proyectos.servicios import calcular_avance

ESTADOS_ACTIVOS = [Proyecto.Estado.EN_EJECUCION, Proyecto.Estado.PLANIFICADO]


def fin_de_mes(anio, mes):
    return date(anio, mes, calendar.monthrange(anio, mes)[1])


def cortes_mensuales(hasta, meses):
    """Fechas de corte de los últimos ``meses`` meses; el último corte es ``hasta`` (hoy)."""
    cortes = []
    anio, mes = hasta.year, hasta.month
    for _ in range(meses):
        cortes.append(fin_de_mes(anio, mes))
        mes -= 1
        if mes == 0:
            anio, mes = anio - 1, 12
    cortes.reverse()
    cortes[-1] = min(cortes[-1], hasta)
    return cortes


def porcentajes_en(filas, evaluaciones_por_fila, cortes):
    """Reconstruye el % de cumplimiento a cada fecha de corte desde el historial de evaluaciones.

    Usa los requisitos que aplican hoy (``filas``) y, para cada uno, la última evaluación hecha
    hasta el corte, con su vencimiento a esa fecha. Antes de la primera evaluación devuelve None:
    no se inventan ceros de cuando la empresa aún no trabajaba con la consultora.
    """
    fechas = [ev[0] for lista in evaluaciones_por_fila.values() for ev in lista]
    primera = min(fechas) if fechas else None
    resultado = []
    for corte in cortes:
        if primera is None or corte < primera:
            resultado.append(None)
            continue
        numerador = denominador = 0
        for fila in filas:
            previas = [ev for ev in evaluaciones_por_fila.get(fila.pk, []) if ev[0] <= corte]
            evaluacion = previas[-1] if previas else None
            peso = fila.requisito.peso
            if evaluacion is not None and not evaluacion[1].cuenta_en_calculo:
                continue
            denominador += 100 * peso
            if evaluacion is None:
                continue
            fecha, nivel = evaluacion
            vigencia = fila.requisito.vigencia_meses
            vence = sumar_meses(fecha, vigencia) if nivel.inicia_vigencia and vigencia else None
            if vence is None or vence >= corte:
                numerador += nivel.valor * peso
        if not denominador:
            resultado.append(None)
        else:
            resultado.append((Decimal(numerador * 100) / denominador).quantize(Decimal("0.1"), ROUND_HALF_UP))
    return resultado


def serie_mensual(empresa, meses=12, hoy=None):
    """[(fecha de corte, % de cumplimiento | None)] de los últimos ``meses`` meses."""
    hoy = hoy or timezone.localdate()
    filas = list(empresa.cumplimientos.filter(aplica=True).select_related("requisito"))
    por_fila = defaultdict(list)
    for ev in (
        Evaluacion.objects.filter(cumplimiento__in=filas)
        .select_related("calificacion")
        .order_by("fecha", "registrado")
    ):
        por_fila[ev.cumplimiento_id].append((ev.fecha, ev.calificacion))
    cortes = cortes_mensuales(hoy, meses)
    return list(zip(cortes, porcentajes_en(filas, por_fila, cortes), strict=True))


def umbrales_semaforo():
    """Umbrales intermedios del semáforo para dibujarlos como referencia (sin 0 ni 100)."""
    return [(r.desde, r.nombre) for r in RangoSemaforo.objects.all() if 0 < r.desde < 100]


def variacion(serie):
    """Puntos de diferencia entre el último valor y el del mes anterior (o None)."""
    valores = [v for _, v in serie]
    if len(valores) < 2 or valores[-1] is None or valores[-2] is None:
        return None
    return valores[-1] - valores[-2]


# ------------------------------------------------------------------ Cartera


@dataclass
class FilaCartera:
    empresa: object
    cumplimiento: Resumen
    avance: object  # Avance del cronograma activo, o None si no hay proyecto en curso

    @property
    def atrasadas(self):
        return self.avance.atrasadas if self.avance else 0

    @property
    def abiertas(self):
        return self.avance.total - self.avance.completadas if self.avance else 0


def cartera(empresas, hoy=None):
    """Resumen de cumplimiento y cronograma de muchas empresas con pocas consultas."""
    hoy = hoy or timezone.localdate()
    empresas = list(empresas.select_related("pais", "sector", "tecnico_asignado"))
    ids = [e.pk for e in empresas]
    filas = defaultdict(list)
    for fila in Cumplimiento.objects.filter(empresa_id__in=ids, aplica=True).select_related(
        "requisito", "calificacion"
    ):
        filas[fila.empresa_id].append(fila)
    actividades = defaultdict(list)
    for actividad in Actividad.objects.filter(
        proyecto__empresa_id__in=ids, proyecto__estado__in=ESTADOS_ACTIVOS
    ).select_related("proyecto"):
        actividades[actividad.proyecto.empresa_id].append(actividad)
    return [
        FilaCartera(
            empresa=e,
            cumplimiento=calcular(filas[e.pk], e.razon_social),
            avance=calcular_avance(actividades[e.pk], hoy) if actividades[e.pk] else None,
        )
        for e in empresas
    ]


def indicadores(filas):
    con_dato = [f.cumplimiento.porcentaje for f in filas if f.cumplimiento.porcentaje is not None]
    rangos = list(RangoSemaforo.objects.all())
    distribucion = []
    for rango in rangos:
        cantidad = sum(1 for f in filas if f.cumplimiento.semaforo and f.cumplimiento.semaforo.pk == rango.pk)
        distribucion.append({"rango": rango, "cantidad": cantidad})
    sin_datos = sum(1 for f in filas if f.cumplimiento.porcentaje is None)
    maximo = max([d["cantidad"] for d in distribucion] + [sin_datos, 1])
    for d in distribucion:
        d["ancho"] = round(d["cantidad"] * 100 / maximo)
    return {
        "empresas": len(filas),
        "promedio": (sum(con_dato) / len(con_dato)).quantize(Decimal("0.1"), ROUND_HALF_UP) if con_dato else None,
        "distribucion": distribucion,
        "sin_datos": sin_datos,
        "sin_datos_ancho": round(sin_datos * 100 / maximo),
        "vencidos": sum(f.cumplimiento.vencidos for f in filas),
        "por_vencer": sum(f.cumplimiento.por_vencer for f in filas),
        "con_atrasos": sum(1 for f in filas if f.atrasadas),
        "atrasadas": sum(f.atrasadas for f in filas),
        "proyectos_activos": sum(1 for f in filas if f.avance),
    }


def carga_por_tecnico(filas):
    grupos = defaultdict(list)
    for f in filas:
        grupos[f.empresa.tecnico_asignado].append(f)
    resultado = []
    for tecnico, lista in grupos.items():
        con_dato = [f.cumplimiento.porcentaje for f in lista if f.cumplimiento.porcentaje is not None]
        resultado.append({
            "tecnico": tecnico,
            "empresas": len(lista),
            "promedio": (sum(con_dato) / len(con_dato)).quantize(Decimal("0.1"), ROUND_HALF_UP) if con_dato else None,
            "abiertas": sum(f.abiertas for f in lista),
            "atrasadas": sum(f.atrasadas for f in lista),
            "vencidos": sum(f.cumplimiento.vencidos for f in lista),
            "por_vencer": sum(f.cumplimiento.por_vencer for f in lista),
        })
    resultado.sort(key=lambda r: (-r["atrasadas"] - r["vencidos"], -r["empresas"]))
    return resultado


def proximos_vencimientos(empresa, dias=60, hoy=None):
    hoy = hoy or timezone.localdate()
    from datetime import timedelta

    return list(
        empresa.cumplimientos.filter(aplica=True, vence_el__isnull=False, vence_el__lte=hoy + timedelta(days=dias))
        .select_related("requisito", "sede")
        .order_by("vence_el")
    )

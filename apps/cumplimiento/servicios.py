"""Lógica de la matriz de cumplimiento: generación, evaluación y cálculo de porcentajes.

Reglas de cálculo (documentadas también en el README):
- Porcentaje = Σ(valor × peso) / Σ(100 × peso), sobre las filas que aplican.
- «No aplica» (niveles que no cuentan en el cálculo) se excluye del numerador y del denominador.
- Un requisito sin evaluar o vencido suma 0: la falta de evidencia vigente no es cumplimiento.
"""
import calendar
from collections import OrderedDict
from dataclasses import dataclass, field
from datetime import date
from decimal import ROUND_HALF_UP, Decimal

from django.core.exceptions import ValidationError
from django.db import transaction
from django.db.models import Count
from django.utils import timezone

from apps.normativa.models import Requisito

from .models import Cumplimiento, Evaluacion, RangoSemaforo


def sumar_meses(fecha, meses):
    mes = fecha.month - 1 + meses
    anio = fecha.year + mes // 12
    mes = mes % 12 + 1
    dia = min(fecha.day, calendar.monthrange(anio, mes)[1])
    return date(anio, mes, dia)


# ------------------------------------------------------------------ Generación


@transaction.atomic
def generar_matriz(empresa):
    """Crea las filas que faltan y desactiva las que ya no aplican. Se puede repetir sin duplicar.

    Devuelve un dict con los contadores ``creados``, ``reactivados`` y ``desactivados``.
    """
    sedes = list(empresa.sedes.filter(activo=True).select_related("empresa"))
    esperadas = set()
    for requisito in Requisito.objects.aplicables_a(empresa):
        if requisito.ambito == Requisito.Ambito.EMPRESA:
            esperadas.add((None, requisito.pk))
        else:
            esperadas.update((sede.pk, requisito.pk) for sede in sedes if requisito.aplica_a_sede(sede))

    existentes = {(c.sede_id, c.requisito_id): c for c in empresa.cumplimientos.all()}

    nuevos = [
        Cumplimiento(empresa=empresa, sede_id=sede_id, requisito_id=requisito_id)
        for sede_id, requisito_id in esperadas - existentes.keys()
    ]
    Cumplimiento.objects.bulk_create(nuevos)

    reactivar = [c.pk for clave, c in existentes.items() if clave in esperadas and not c.aplica]
    desactivar = [c.pk for clave, c in existentes.items() if clave not in esperadas and c.aplica]
    Cumplimiento.objects.filter(pk__in=reactivar).update(aplica=True)
    Cumplimiento.objects.filter(pk__in=desactivar).update(aplica=False)
    return {"creados": len(nuevos), "reactivados": len(reactivar), "desactivados": len(desactivar)}


# ------------------------------------------------------------------ Evaluación


@transaction.atomic
def registrar_evaluacion(cumplimiento, *, calificacion, usuario, observaciones="", justificacion="", fecha=None):
    """Califica un requisito, calcula su vencimiento y guarda la evaluación en el historial."""
    fecha = fecha or timezone.localdate()
    justificacion = (justificacion or "").strip()
    if calificacion.requiere_justificacion and not justificacion:
        raise ValidationError({"justificacion": "Indique por qué el requisito no aplica."})
    if fecha > timezone.localdate():
        raise ValidationError({"fecha": "La fecha de evaluación no puede ser futura."})

    vigencia = cumplimiento.requisito.vigencia_meses
    cumplimiento.calificacion = calificacion
    cumplimiento.fecha_evaluacion = fecha
    cumplimiento.observaciones = observaciones
    cumplimiento.justificacion = justificacion if calificacion.requiere_justificacion else ""
    cumplimiento.vence_el = sumar_meses(fecha, vigencia) if calificacion.inicia_vigencia and vigencia else None
    cumplimiento.evaluado_por = usuario
    cumplimiento.save()

    Evaluacion.objects.create(
        cumplimiento=cumplimiento,
        calificacion=calificacion,
        fecha=fecha,
        observaciones=observaciones,
        justificacion=cumplimiento.justificacion,
        usuario=usuario,
    )
    return cumplimiento


# ------------------------------------------------------------------ Cálculo


@dataclass
class Resumen:
    nombre: str = ""
    porcentaje: Decimal | None = None
    total: int = 0
    evaluados: int = 0
    sin_evaluar: int = 0
    no_aplica: int = 0
    vencidos: int = 0
    por_vencer: int = 0
    semaforo: RangoSemaforo | None = None
    filas: list = field(default_factory=list, repr=False)

    @property
    def avance_evaluacion(self):
        """Porcentaje de requisitos que ya tienen una calificación."""
        if not self.total:
            return 0
        return round(self.evaluados * 100 / self.total)


def calcular(filas, nombre=""):
    """Resumen de un conjunto de filas de la matriz (solo se consideran las que aplican)."""
    filas = [f for f in filas if f.aplica]
    resumen = Resumen(nombre=nombre, total=len(filas), filas=filas)
    numerador = denominador = 0
    for fila in filas:
        if fila.calificacion_id is None:
            resumen.sin_evaluar += 1
        else:
            resumen.evaluados += 1
        if fila.vencido:
            resumen.vencidos += 1
        elif fila.por_vencer:
            resumen.por_vencer += 1
        if fila.excluido:
            resumen.no_aplica += 1
            continue
        peso = fila.requisito.peso
        numerador += fila.valor_efectivo * peso
        denominador += 100 * peso
    if denominador:
        resumen.porcentaje = (Decimal(numerador * 100) / denominador).quantize(Decimal("0.1"), ROUND_HALF_UP)
        resumen.semaforo = RangoSemaforo.para(resumen.porcentaje)
    return resumen


def filas_de(empresa):
    return list(
        empresa.cumplimientos.filter(aplica=True)
        .select_related("requisito__norma", "requisito__grupo", "sede", "calificacion")
        .annotate(num_evidencias=Count("evidencias"))
        # Con annotate (GROUP BY) Django no aplica Meta.ordering: se indica explícitamente.
        .order_by(*Cumplimiento._meta.ordering)
    )


def agrupar(filas, clave, nombre):
    grupos = OrderedDict()
    for fila in filas:
        grupos.setdefault(clave(fila), []).append(fila)
    return [calcular(lista, nombre(lista[0])) for lista in grupos.values()]


def tablero(empresa):
    """Todo lo que muestra la cabecera de la matriz: global, por sede, por grupo y por norma."""
    filas = filas_de(empresa)
    por_sede = []
    filas_empresa = [f for f in filas if f.sede_id is None]
    for sede in empresa.sedes.filter(activo=True):
        # Cada sede se mide con sus requisitos propios más los que se evalúan a nivel de empresa.
        propias = [f for f in filas if f.sede_id == sede.pk]
        por_sede.append(calcular(propias + filas_empresa, sede.nombre))
    return {
        "global": calcular(filas, empresa.razon_social),
        "por_sede": por_sede,
        "por_grupo": agrupar(filas, lambda f: f.requisito.grupo_id, lambda f: f.requisito.grupo.nombre),
        "por_norma": agrupar(filas, lambda f: f.requisito.norma_id, lambda f: str(f.requisito.norma)),
        "filas": filas,
    }

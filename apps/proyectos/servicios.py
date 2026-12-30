"""Lógica de proyectos: generación desde plantilla, avance real vs planificado y correos."""
from collections import OrderedDict, defaultdict
from dataclasses import dataclass, field
from datetime import timedelta

from django.conf import settings
from django.core.mail import send_mail
from django.db import transaction
from django.db.models import Q
from django.template.loader import render_to_string
from django.urls import reverse
from django.utils import timezone

from apps.cuentas.models import Usuario
from apps.cumplimiento.models import Cumplimiento

from .models import Actividad, AvancePublicado, PlantillaProyecto, Proyecto


def plantillas_para(empresa):
    """Plantillas activas del plan de la empresa que sirven para su tamaño."""
    return PlantillaProyecto.objects.filter(activa=True, plan=empresa.plan).filter(
        Q(categoria="") | Q(categoria=empresa.categoria)
    )


@transaction.atomic
def crear_desde_plantilla(*, empresa, plantilla, fecha_inicio, nombre=""):
    """Crea el proyecto y su cronograma. Omite actividades de requisitos que no aplican a la empresa.

    Devuelve ``(proyecto, omitidas)`` donde ``omitidas`` es la lista de actividades no creadas.
    """
    proyecto = Proyecto.objects.create(
        empresa=empresa, plantilla=plantilla, nombre=nombre or plantilla.nombre, fecha_inicio=fecha_inicio,
        descripcion=plantilla.descripcion,
    )
    aplicables = set(
        Cumplimiento.objects.filter(empresa=empresa, aplica=True).values_list("requisito_id", flat=True)
    )
    omitidas, nuevas = [], []
    for base in plantilla.actividades.select_related("requisito"):
        if base.requisito_id and base.requisito_id not in aplicables:
            omitidas.append(base)
            continue
        inicio = fecha_inicio + timedelta(days=base.dia_inicio)
        nuevas.append(Actividad(
            proyecto=proyecto, fase=base.fase, nombre=base.nombre, descripcion=base.descripcion,
            fecha_inicio=inicio, fecha_fin=inicio + timedelta(days=max(base.duracion_dias, 1) - 1),
            responsable=base.responsable, requisito=base.requisito, orden=base.orden,
        ))
    Actividad.objects.bulk_create(nuevas)
    return proyecto, omitidas


@dataclass
class Avance:
    real: int = 0
    planificado: int = 0
    total: int = 0
    completadas: int = 0
    atrasadas: int = 0
    en_curso: int = 0
    pendientes: int = 0
    fecha_fin: object = None
    fases: list = field(default_factory=list)

    @property
    def diferencia(self):
        """Puntos de avance por encima (+) o por debajo (−) de lo planificado."""
        return self.real - self.planificado


def calcular_avance(actividades, hoy=None):
    """Avance ponderado por la duración de cada actividad, real y planificado a la fecha."""
    hoy = hoy or timezone.localdate()
    actividades = list(actividades)
    resultado = Avance(total=len(actividades))
    if not actividades:
        return resultado
    peso_total = real = planificado = 0
    for a in actividades:
        peso = a.duracion_dias
        peso_total += peso
        real += a.avance * peso
        planificado += a.avance_planificado_en(hoy) * peso
        estado = a.estado_en(hoy)
        if estado == Actividad.Estado.COMPLETADA:
            resultado.completadas += 1
        elif estado == Actividad.Estado.ATRASADA:
            resultado.atrasadas += 1
        elif estado == Actividad.Estado.EN_CURSO:
            resultado.en_curso += 1
        else:
            resultado.pendientes += 1
    resultado.real = round(real / peso_total)
    resultado.planificado = round(planificado / peso_total)
    resultado.fecha_fin = max(a.fecha_fin for a in actividades)
    return resultado


def avance_por_fase(actividades, hoy=None):
    fases = OrderedDict()
    for a in actividades:
        fases.setdefault(a.fase or "Sin fase", []).append(a)
    return [(nombre, calcular_avance(lista, hoy), lista) for nombre, lista in fases.items()]


# ------------------------------------------------------------------ Gantt


def gantt(proyecto, actividades, hoy=None):
    """Posiciones en % para dibujar el diagrama de Gantt con HTML y CSS (sin librerías)."""
    hoy = hoy or timezone.localdate()
    actividades = list(actividades)
    if not actividades:
        return None
    inicio = min(min(a.fecha_inicio for a in actividades), proyecto.fecha_inicio)
    fin = max(a.fecha_fin for a in actividades)
    dias = (fin - inicio).days + 1

    def pos(fecha):
        return round((fecha - inicio).days * 100 / dias, 3)

    meses = []
    cursor = inicio.replace(day=1)
    while cursor <= fin:
        siguiente = (cursor.replace(day=28) + timedelta(days=4)).replace(day=1)
        desde, hasta = max(cursor, inicio), min(siguiente - timedelta(days=1), fin)
        meses.append({"fecha": cursor, "izquierda": pos(desde), "ancho": round(((hasta - desde).days + 1) * 100 / dias, 3)})
        cursor = siguiente
    filas = [
        {
            "actividad": a,
            "estado": a.estado_en(hoy),
            "izquierda": pos(a.fecha_inicio),
            "ancho": max(round(a.duracion_dias * 100 / dias, 3), 0.8),
        }
        for a in actividades
    ]
    return {
        "inicio": inicio,
        "fin": fin,
        "meses": meses,
        "filas": filas,
        "hoy": pos(hoy) if inicio <= hoy <= fin else None,
    }


# ------------------------------------------------------------------ Correos


def destinatarios_cliente(empresa):
    """Usuarios cliente activos con acceso activo a la empresa y contraseña ya creada."""
    return [
        u for u in Usuario.objects.filter(
            rol=Usuario.Rol.CLIENTE, is_active=True, accesos__empresa=empresa, accesos__activo=True
        ).distinct()
        if u.has_usable_password()
    ]


def publicar_avance(proyecto, *, resumen, usuario):
    """Guarda el avance publicado y avisa por correo a los usuarios del cliente."""
    avance = calcular_avance(proyecto.actividades.all())
    destinatarios = destinatarios_cliente(proyecto.empresa)
    publicado = AvancePublicado.objects.create(
        proyecto=proyecto, resumen=resumen, avance_real=avance.real, avance_planificado=avance.planificado,
        publicado_por=usuario, notificados=len(destinatarios),
    )
    if destinatarios:
        contexto = {
            "proyecto": proyecto,
            "publicado": publicado,
            "avance": avance,
            "enlace": settings.SITIO_URL.rstrip("/")
            + reverse("proyectos:detalle", args=[proyecto.empresa_id, proyecto.pk]),
        }
        asunto = render_to_string("proyectos/correo/avance_asunto.txt", contexto).strip()
        cuerpo = render_to_string("proyectos/correo/avance.txt", contexto)
        # Un correo por usuario: ningún cliente ve las direcciones de los demás.
        for usuario_cliente in destinatarios:
            send_mail(asunto, cuerpo, None, [usuario_cliente.email])
    return publicado


def alertas_por_tecnico(hoy=None):
    """Agrupa por técnico las actividades atrasadas o por vencer y los requisitos vencidos o por vencer.

    Solo considera proyectos en ejecución o planificados de empresas activas. Devuelve
    ``{tecnico: {"atrasadas": [...], "por_vencer": [...], "requisitos_vencidos": [...], "requisitos_por_vencer": [...]}}``.
    """
    hoy = hoy or timezone.localdate()
    dias_actividad = settings.DIAS_ALERTA_ACTIVIDADES
    dias_requisito = settings.DIAS_ALERTA_VENCIMIENTO
    alertas = defaultdict(lambda: defaultdict(list))

    base = Actividad.objects.filter(
        proyecto__estado__in=[Proyecto.Estado.EN_EJECUCION, Proyecto.Estado.PLANIFICADO],
        proyecto__empresa__estado="activo",
        proyecto__empresa__tecnico_asignado__isnull=False,
        proyecto__empresa__tecnico_asignado__is_active=True,
    ).select_related("proyecto__empresa__tecnico_asignado")
    for a in base.atrasadas(hoy):
        alertas[a.proyecto.empresa.tecnico_asignado]["atrasadas"].append(a)
    for a in base.por_vencer(dias_actividad, hoy):
        alertas[a.proyecto.empresa.tecnico_asignado]["por_vencer"].append(a)

    filas = Cumplimiento.objects.filter(
        aplica=True,
        vence_el__isnull=False,
        vence_el__lte=hoy + timedelta(days=dias_requisito),
        empresa__estado="activo",
        empresa__tecnico_asignado__isnull=False,
        empresa__tecnico_asignado__is_active=True,
    ).select_related("empresa__tecnico_asignado", "requisito", "sede")
    for c in filas:
        clave = "requisitos_vencidos" if c.vence_el < hoy else "requisitos_por_vencer"
        alertas[c.empresa.tecnico_asignado][clave].append(c)
    return alertas


def enviar_alertas(hoy=None):
    """Envía un único correo de resumen a cada técnico que tenga algo pendiente. Devuelve cuántos envió."""
    hoy = hoy or timezone.localdate()
    enviados = 0
    for tecnico, grupos in alertas_por_tecnico(hoy).items():
        contexto = {
            "tecnico": tecnico,
            "hoy": hoy,
            "sitio": settings.SITIO_URL.rstrip("/"),
            "dias_actividad": settings.DIAS_ALERTA_ACTIVIDADES,
            **{clave: sorted(lista, key=lambda x: (x.fecha_fin if hasattr(x, "fecha_fin") else x.vence_el))
               for clave, lista in grupos.items()},
        }
        total = sum(len(lista) for lista in grupos.values())
        asunto = f"Partner SSO · {total} pendiente{'s' if total != 1 else ''} de seguimiento al {hoy:%d/%m/%Y}"
        send_mail(asunto, render_to_string("proyectos/correo/alertas.txt", contexto), None, [tecnico.email])
        enviados += 1
    return enviados

"""Plantillas de proyecto, cronogramas, actividades y avances publicados al cliente.

Las plantillas son datos editables: definen las fases y actividades típicas de cada plan
(Plan Integral, Outsourcing, Documentación) con su duración y el requisito legal que atienden.
Al crear un proyecto, el cronograma se genera desde la plantilla a partir de una fecha de inicio.
"""
import os
import uuid
from datetime import timedelta

from django.conf import settings
from django.core.validators import FileExtensionValidator, MaxValueValidator
from django.db import models
from django.utils import timezone
from simple_history.models import HistoricalRecords

from apps.cumplimiento.models import EXTENSIONES_EVIDENCIA, validar_tamano
from apps.empresas.models import Empresa
from apps.nucleo.models import ModeloBase


class PlantillaProyecto(ModeloBase):
    nombre = models.CharField("nombre", max_length=150, unique=True)
    plan = models.CharField("plan", max_length=20, choices=Empresa.Plan.choices)
    categoria = models.CharField(
        "categoría de empresa",
        max_length=10,
        choices=Empresa.Categoria.choices,
        blank=True,
        help_text="Vacío: sirve para empresas de cualquier tamaño.",
    )
    descripcion = models.TextField("descripción", blank=True)
    activa = models.BooleanField("activa", default=True)

    history = HistoricalRecords()

    class Meta:
        verbose_name = "plantilla de proyecto"
        verbose_name_plural = "plantillas de proyecto"
        ordering = ["plan", "nombre"]

    def __str__(self):
        return self.nombre

    @property
    def duracion_dias(self):
        fin = max((a.dia_inicio + a.duracion_dias for a in self.actividades.all()), default=0)
        return fin


class PlantillaActividad(models.Model):
    class Responsable(models.TextChoices):
        TECNICO = "tecnico", "Técnico SSO"
        CLIENTE = "cliente", "Cliente"
        CONJUNTO = "conjunto", "Técnico y cliente"

    plantilla = models.ForeignKey(PlantillaProyecto, on_delete=models.CASCADE, related_name="actividades")
    fase = models.CharField("fase", max_length=80)
    nombre = models.CharField("actividad", max_length=200)
    descripcion = models.TextField("descripción", blank=True)
    dia_inicio = models.PositiveSmallIntegerField(
        "día de inicio", default=0, help_text="Días desde el inicio del proyecto (0 = primer día)."
    )
    duracion_dias = models.PositiveSmallIntegerField("duración (días)", default=1)
    responsable = models.CharField("responsable", max_length=20, choices=Responsable.choices, default=Responsable.TECNICO)
    requisito = models.ForeignKey(
        "normativa.Requisito",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="actividades_plantilla",
        verbose_name="requisito vinculado",
        help_text="Si el requisito no aplica a la empresa, la actividad no se crea.",
    )
    orden = models.PositiveSmallIntegerField("orden", default=0)

    class Meta:
        verbose_name = "actividad de plantilla"
        verbose_name_plural = "actividades de la plantilla"
        ordering = ["orden", "dia_inicio"]

    def __str__(self):
        return self.nombre


class Proyecto(ModeloBase):
    class Estado(models.TextChoices):
        PLANIFICADO = "planificado", "Planificado"
        EN_EJECUCION = "en_ejecucion", "En ejecución"
        SUSPENDIDO = "suspendido", "Suspendido"
        FINALIZADO = "finalizado", "Finalizado"

    empresa = models.ForeignKey(Empresa, on_delete=models.CASCADE, related_name="proyectos", verbose_name="empresa")
    plantilla = models.ForeignKey(
        PlantillaProyecto, on_delete=models.SET_NULL, null=True, blank=True, verbose_name="plantilla"
    )
    nombre = models.CharField("nombre", max_length=200)
    fecha_inicio = models.DateField("fecha de inicio")
    estado = models.CharField("estado", max_length=20, choices=Estado.choices, default=Estado.EN_EJECUCION)
    descripcion = models.TextField("descripción", blank=True)

    history = HistoricalRecords()

    class Meta:
        verbose_name = "proyecto"
        verbose_name_plural = "proyectos"
        ordering = ["-fecha_inicio", "nombre"]

    def __str__(self):
        return f"{self.nombre} · {self.empresa}"

    @property
    def fecha_fin(self):
        return self.actividades.aggregate(fin=models.Max("fecha_fin"))["fin"]


class ActividadQuerySet(models.QuerySet):
    def pendientes(self):
        return self.filter(avance__lt=100)

    def atrasadas(self, hoy=None):
        return self.pendientes().filter(fecha_fin__lt=hoy or timezone.localdate())

    def por_vencer(self, dias, hoy=None):
        hoy = hoy or timezone.localdate()
        return self.pendientes().filter(fecha_fin__gte=hoy, fecha_fin__lte=hoy + timedelta(days=dias))


class Actividad(ModeloBase):
    class Estado(models.TextChoices):
        PENDIENTE = "pendiente", "Pendiente"
        EN_CURSO = "en_curso", "En curso"
        ATRASADA = "atrasada", "Atrasada"
        COMPLETADA = "completada", "Completada"

    proyecto = models.ForeignKey(Proyecto, on_delete=models.CASCADE, related_name="actividades", verbose_name="proyecto")
    fase = models.CharField("fase", max_length=80, blank=True)
    nombre = models.CharField("actividad", max_length=200)
    descripcion = models.TextField("descripción", blank=True)
    fecha_inicio = models.DateField("fecha de inicio")
    fecha_fin = models.DateField("fecha de fin")
    responsable = models.CharField(
        "responsable", max_length=20, choices=PlantillaActividad.Responsable.choices,
        default=PlantillaActividad.Responsable.TECNICO,
    )
    responsable_detalle = models.CharField(
        "persona responsable", max_length=150, blank=True, help_text="Ej.: Talento Humano, Ing. Pérez."
    )
    avance = models.PositiveSmallIntegerField("avance (%)", default=0, validators=[MaxValueValidator(100)])
    fecha_completada = models.DateField("completada el", null=True, blank=True)
    requisito = models.ForeignKey(
        "normativa.Requisito", on_delete=models.SET_NULL, null=True, blank=True, verbose_name="requisito vinculado"
    )
    orden = models.PositiveSmallIntegerField("orden", default=0)

    objects = ActividadQuerySet.as_manager()
    history = HistoricalRecords()

    class Meta:
        verbose_name = "actividad"
        verbose_name_plural = "actividades"
        ordering = ["fecha_inicio", "orden", "pk"]

    def __str__(self):
        return self.nombre

    def save(self, *args, **kwargs):
        if self.avance >= 100 and self.fecha_completada is None:
            self.fecha_completada = timezone.localdate()
        elif self.avance < 100:
            self.fecha_completada = None
        super().save(*args, **kwargs)

    @property
    def duracion_dias(self):
        return (self.fecha_fin - self.fecha_inicio).days + 1

    def estado_en(self, hoy):
        if self.avance >= 100:
            return self.Estado.COMPLETADA
        if self.fecha_fin < hoy:
            return self.Estado.ATRASADA
        if self.avance > 0 or self.fecha_inicio <= hoy:
            return self.Estado.EN_CURSO
        return self.Estado.PENDIENTE

    @property
    def estado(self):
        return self.estado_en(timezone.localdate())

    def avance_planificado_en(self, hoy):
        """Porcentaje que debería llevar hoy si avanzara de forma pareja entre inicio y fin."""
        if hoy < self.fecha_inicio:
            return 0
        if hoy >= self.fecha_fin:
            return 100
        transcurridos = (hoy - self.fecha_inicio).days + 1
        return round(transcurridos * 100 / self.duracion_dias)


class ComentarioActividad(models.Model):
    actividad = models.ForeignKey(Actividad, on_delete=models.CASCADE, related_name="comentarios")
    autor = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, verbose_name="autor")
    texto = models.TextField("comentario")
    creado = models.DateTimeField("creado", auto_now_add=True)

    class Meta:
        verbose_name = "comentario"
        verbose_name_plural = "comentarios"
        ordering = ["creado"]

    def __str__(self):
        return self.texto[:60]


def ruta_adjunto(instancia, nombre_archivo):
    extension = os.path.splitext(nombre_archivo)[1].lower()
    return f"adjuntos/{instancia.actividad.proyecto.empresa_id}/{uuid.uuid4().hex}{extension}"


class AdjuntoActividad(ModeloBase):
    actividad = models.ForeignKey(Actividad, on_delete=models.CASCADE, related_name="adjuntos")
    archivo = models.FileField(
        "archivo", upload_to=ruta_adjunto, validators=[FileExtensionValidator(EXTENSIONES_EVIDENCIA), validar_tamano]
    )
    nombre_original = models.CharField("nombre del archivo", max_length=255)
    cargado_por = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True)

    class Meta:
        verbose_name = "adjunto"
        verbose_name_plural = "adjuntos"
        ordering = ["-creado"]

    def __str__(self):
        return self.nombre_original


class AvancePublicado(models.Model):
    """Resumen de avance que el técnico publica para el cliente; se le notifica por correo."""

    proyecto = models.ForeignKey(Proyecto, on_delete=models.CASCADE, related_name="avances_publicados")
    resumen = models.TextField("resumen para el cliente")
    avance_real = models.PositiveSmallIntegerField("avance real (%)")
    avance_planificado = models.PositiveSmallIntegerField("avance planificado (%)")
    publicado_por = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True)
    notificados = models.PositiveSmallIntegerField("usuarios notificados", default=0)
    creado = models.DateTimeField("publicado", auto_now_add=True)

    class Meta:
        verbose_name = "avance publicado"
        verbose_name_plural = "avances publicados"
        ordering = ["-creado"]

    def __str__(self):
        return f"{self.proyecto} · {self.creado:%d/%m/%Y}"

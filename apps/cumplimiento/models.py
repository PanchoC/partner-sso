"""Matriz de cumplimiento legal por empresa y por sede.

Cada fila de la matriz (``Cumplimiento``) une una empresa, un requisito del catálogo y,
cuando el requisito se evalúa por sede, el centro de trabajo. La escala de calificación y el
semáforo son datos editables en el administrador.
"""
import os
import uuid

from django.conf import settings
from django.core.exceptions import ValidationError
from django.core.validators import FileExtensionValidator, MaxValueValidator
from django.db import models
from django.db.models import Q
from django.utils import timezone
from simple_history.models import HistoricalRecords

from apps.nucleo.models import ModeloBase

EXTENSIONES_EVIDENCIA = ["pdf", "jpg", "jpeg", "png", "webp"]


class NivelCalificacion(models.Model):
    """Escala de calificación de cada requisito (p. ej. Cumple = 100, Cumple parcialmente = 80)."""

    codigo = models.SlugField("código", max_length=30, unique=True)
    nombre = models.CharField("nombre", max_length=60)
    valor = models.PositiveSmallIntegerField("valor (%)", validators=[MaxValueValidator(100)])
    cuenta_en_calculo = models.BooleanField(
        "cuenta en el cálculo", default=True, help_text="Desmarque para «No aplica»: se excluye del porcentaje."
    )
    requiere_justificacion = models.BooleanField("requiere justificación", default=False)
    inicia_vigencia = models.BooleanField(
        "inicia vigencia",
        default=False,
        help_text="Si el requisito tiene vigencia en meses, se calcula su vencimiento desde esta calificación.",
    )
    color = models.CharField("color", max_length=7, default="#9D9D9C", help_text="Hexadecimal, p. ej. #16A34A")
    orden = models.PositiveSmallIntegerField("orden", default=0)

    class Meta:
        verbose_name = "nivel de calificación"
        verbose_name_plural = "escala de calificación"
        ordering = ["orden"]

    def __str__(self):
        return self.nombre if not self.cuenta_en_calculo else f"{self.nombre} ({self.valor} %)"


class RangoSemaforo(models.Model):
    """Rangos para mostrar el porcentaje de cumplimiento (empresa, sede, norma o grupo)."""

    nombre = models.CharField("nombre", max_length=60)
    desde = models.DecimalField("desde (%)", max_digits=5, decimal_places=2, unique=True)
    color = models.CharField("color", max_length=7)

    class Meta:
        verbose_name = "rango del semáforo"
        verbose_name_plural = "semáforo de cumplimiento"
        ordering = ["-desde"]

    def __str__(self):
        return f"{self.nombre} (desde {self.desde:g} %)"

    @classmethod
    def para(cls, porcentaje):
        if porcentaje is None:
            return None
        return cls.objects.filter(desde__lte=porcentaje).order_by("-desde").first()


class Cumplimiento(ModeloBase):
    empresa = models.ForeignKey(
        "empresas.Empresa", on_delete=models.CASCADE, related_name="cumplimientos", verbose_name="empresa"
    )
    sede = models.ForeignKey(
        "empresas.CentroTrabajo",
        on_delete=models.CASCADE,
        null=True,
        blank=True,
        related_name="cumplimientos",
        verbose_name="sede",
    )
    requisito = models.ForeignKey(
        "normativa.Requisito", on_delete=models.PROTECT, related_name="cumplimientos", verbose_name="requisito"
    )
    calificacion = models.ForeignKey(
        NivelCalificacion, on_delete=models.PROTECT, null=True, blank=True, verbose_name="calificación"
    )
    observaciones = models.TextField("observaciones", blank=True)
    justificacion = models.TextField("justificación de «No aplica»", blank=True)
    fecha_evaluacion = models.DateField("fecha de evaluación", null=True, blank=True)
    vence_el = models.DateField("vence el", null=True, blank=True)
    evaluado_por = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, verbose_name="evaluado por"
    )
    aplica = models.BooleanField(
        "aplica actualmente",
        default=True,
        help_text="Se desactiva si, por cambios en la empresa o el catálogo, el requisito deja de aplicar. "
        "La fila se conserva para no perder el historial.",
    )

    history = HistoricalRecords()

    class Meta:
        verbose_name = "cumplimiento de requisito"
        verbose_name_plural = "matriz de cumplimiento"
        ordering = ["requisito__grupo__orden", "requisito__orden", "requisito__codigo", "sede__nombre"]
        constraints = [
            models.UniqueConstraint(
                fields=["empresa", "requisito"], condition=Q(sede__isnull=True), name="cumplimiento_unico_empresa"
            ),
            models.UniqueConstraint(
                fields=["sede", "requisito"], condition=Q(sede__isnull=False), name="cumplimiento_unico_sede"
            ),
        ]

    def __str__(self):
        donde = self.sede.nombre if self.sede_id else self.empresa.razon_social
        return f"{self.requisito.codigo} · {donde}"

    @property
    def vencido(self):
        return bool(self.vence_el and self.vence_el < timezone.localdate())

    @property
    def por_vencer(self):
        if not self.vence_el or self.vencido:
            return False
        return (self.vence_el - timezone.localdate()).days <= settings.DIAS_ALERTA_VENCIMIENTO

    @property
    def excluido(self):
        """«No aplica» (o cualquier nivel que no cuenta) se excluye del porcentaje."""
        return self.calificacion_id is not None and not self.calificacion.cuenta_en_calculo

    @property
    def valor_efectivo(self):
        """Valor que suma al porcentaje: sin evaluar o vencido cuentan como 0."""
        if self.calificacion_id is None or self.vencido:
            return 0
        return self.calificacion.valor

    @property
    def estado_texto(self):
        if self.calificacion_id is None:
            return "Sin evaluar"
        if self.vencido:
            return "Vencido"
        return self.calificacion.nombre


class Evaluacion(models.Model):
    """Historial de evaluaciones de un requisito: permite ver la evolución en el tiempo."""

    cumplimiento = models.ForeignKey(Cumplimiento, on_delete=models.CASCADE, related_name="evaluaciones")
    calificacion = models.ForeignKey(NivelCalificacion, on_delete=models.PROTECT, verbose_name="calificación")
    fecha = models.DateField("fecha de evaluación")
    observaciones = models.TextField("observaciones", blank=True)
    justificacion = models.TextField("justificación", blank=True)
    usuario = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, verbose_name="usuario")
    registrado = models.DateTimeField("registrado", auto_now_add=True)

    class Meta:
        verbose_name = "evaluación"
        verbose_name_plural = "historial de evaluaciones"
        ordering = ["-fecha", "-registrado"]

    def __str__(self):
        return f"{self.cumplimiento} · {self.calificacion} · {self.fecha:%d/%m/%Y}"


def ruta_evidencia(instancia, nombre_archivo):
    """Nombre aleatorio: el nombre original se guarda aparte y la ruta no es adivinable."""
    extension = os.path.splitext(nombre_archivo)[1].lower()
    return f"evidencias/{instancia.cumplimiento.empresa_id}/{uuid.uuid4().hex}{extension}"


def validar_tamano(archivo):
    limite = settings.EVIDENCIA_TAMANO_MAXIMO_MB * 1024 * 1024
    if archivo.size > limite:
        raise ValidationError(f"El archivo supera el máximo de {settings.EVIDENCIA_TAMANO_MAXIMO_MB} MB.")


class Evidencia(ModeloBase):
    cumplimiento = models.ForeignKey(Cumplimiento, on_delete=models.CASCADE, related_name="evidencias")
    archivo = models.FileField(
        "archivo",
        upload_to=ruta_evidencia,
        validators=[FileExtensionValidator(EXTENSIONES_EVIDENCIA), validar_tamano],
        help_text=f"PDF o imagen ({', '.join(EXTENSIONES_EVIDENCIA)}).",
    )
    nombre_original = models.CharField("nombre del archivo", max_length=255)
    descripcion = models.CharField("descripción", max_length=255, blank=True)
    cargado_por = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, verbose_name="cargado por"
    )

    history = HistoricalRecords()

    class Meta:
        verbose_name = "evidencia"
        verbose_name_plural = "evidencias"
        ordering = ["-creado"]

    def __str__(self):
        return self.nombre_original

    @property
    def es_imagen(self):
        return os.path.splitext(self.nombre_original)[1].lower() in {".jpg", ".jpeg", ".png", ".webp"}


class PlanAccion(ModeloBase):
    class Estado(models.TextChoices):
        PENDIENTE = "pendiente", "Pendiente"
        EN_CURSO = "en_curso", "En curso"
        CERRADO = "cerrado", "Cerrado"

    cumplimiento = models.ForeignKey(Cumplimiento, on_delete=models.CASCADE, related_name="planes")
    accion = models.TextField("acción")
    responsable = models.CharField("responsable", max_length=150, blank=True)
    fecha_compromiso = models.DateField("fecha compromiso", null=True, blank=True)
    estado = models.CharField("estado", max_length=20, choices=Estado.choices, default=Estado.PENDIENTE)
    fecha_cierre = models.DateField("fecha de cierre", null=True, blank=True)

    history = HistoricalRecords()

    class Meta:
        verbose_name = "plan de acción"
        verbose_name_plural = "planes de acción"
        ordering = ["estado", "fecha_compromiso"]

    def __str__(self):
        return self.accion[:80]

    @property
    def atrasado(self):
        return (
            self.estado != self.Estado.CERRADO
            and self.fecha_compromiso is not None
            and self.fecha_compromiso < timezone.localdate()
        )

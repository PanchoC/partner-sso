"""Reportes generados (PDF y Excel) con su historial y publicación al cliente."""
import os
import uuid

from django.conf import settings
from django.db import models

from apps.empresas.models import Empresa


def ruta_reporte(instancia, nombre_archivo):
    extension = os.path.splitext(nombre_archivo)[1].lower()
    return f"reportes/{instancia.empresa_id}/{uuid.uuid4().hex}{extension}"


class Reporte(models.Model):
    class Tipo(models.TextChoices):
        EJECUTIVO = "ejecutivo", "Informe ejecutivo mensual (PDF)"
        MATRIZ = "matriz", "Matriz de cumplimiento (Excel)"
        CRONOGRAMA = "cronograma", "Avance del cronograma (Excel)"

    empresa = models.ForeignKey(Empresa, on_delete=models.CASCADE, related_name="reportes", verbose_name="empresa")
    tipo = models.CharField("tipo", max_length=20, choices=Tipo.choices)
    periodo = models.DateField("período", help_text="Primer día del mes que informa.")
    archivo = models.FileField("archivo", upload_to=ruta_reporte)
    nombre_archivo = models.CharField("nombre del archivo", max_length=200)
    generado_por = models.ForeignKey(
        settings.AUTH_USER_MODEL, on_delete=models.SET_NULL, null=True, blank=True, verbose_name="generado por"
    )
    automatico = models.BooleanField("generado automáticamente", default=False)
    publicado = models.BooleanField("publicado al cliente", default=False)
    publicado_el = models.DateTimeField("publicado el", null=True, blank=True)
    notificados = models.PositiveSmallIntegerField("usuarios notificados", default=0)
    creado = models.DateTimeField("generado el", auto_now_add=True)

    class Meta:
        verbose_name = "reporte"
        verbose_name_plural = "reportes"
        ordering = ["-creado"]

    def __str__(self):
        return f"{self.get_tipo_display()} · {self.empresa} · {self.periodo:%m/%Y}"

    @property
    def es_pdf(self):
        return self.nombre_archivo.lower().endswith(".pdf")

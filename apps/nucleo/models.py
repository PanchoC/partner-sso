"""Modelos base y catálogos compartidos por toda la plataforma."""
from django.db import models


class ModeloBase(models.Model):
    """Agrega fechas de creación y última modificación a todos los modelos."""

    creado = models.DateTimeField("creado", auto_now_add=True)
    actualizado = models.DateTimeField("actualizado", auto_now=True)

    class Meta:
        abstract = True


class Pais(models.Model):
    """País donde opera una empresa cliente. También se usará en el catálogo normativo."""

    codigo = models.CharField("código ISO", max_length=2, unique=True)
    nombre = models.CharField("nombre", max_length=80)
    activo = models.BooleanField("activo", default=True)

    class Meta:
        verbose_name = "país"
        verbose_name_plural = "países"
        ordering = ["nombre"]

    def __str__(self):
        return self.nombre


class Sector(models.Model):
    """Sector económico de la empresa cliente (parametrizable desde el administrador)."""

    nombre = models.CharField("nombre", max_length=100, unique=True)
    activo = models.BooleanField("activo", default=True)

    class Meta:
        verbose_name = "sector económico"
        verbose_name_plural = "sectores económicos"
        ordering = ["nombre"]

    def __str__(self):
        return self.nombre

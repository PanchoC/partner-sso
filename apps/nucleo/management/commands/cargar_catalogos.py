"""Carga países y sectores base. Se puede ejecutar varias veces sin duplicar datos."""
from django.core.management.base import BaseCommand

from apps.nucleo.models import Pais, Sector

PAISES = [
    ("EC", "Ecuador"), ("PE", "Perú"), ("CO", "Colombia"), ("CL", "Chile"), ("MX", "México"),
    ("PA", "Panamá"), ("BO", "Bolivia"), ("AR", "Argentina"), ("CR", "Costa Rica"),
    ("GT", "Guatemala"), ("DO", "República Dominicana"), ("PY", "Paraguay"), ("UY", "Uruguay"),
]

SECTORES = [
    "Agroindustria", "Comercio", "Construcción", "Educación", "Industria manufacturera",
    "Logística y transporte", "Minería y petróleo", "Salud", "Servicios", "Tecnología",
]


class Command(BaseCommand):
    help = "Carga los catálogos base de países y sectores económicos."

    def handle(self, *args, **options):
        nuevos_paises = sum(
            Pais.objects.get_or_create(codigo=codigo, defaults={"nombre": nombre})[1]
            for codigo, nombre in PAISES
        )
        nuevos_sectores = sum(Sector.objects.get_or_create(nombre=nombre)[1] for nombre in SECTORES)
        self.stdout.write(
            self.style.SUCCESS(f"Catálogos listos ({nuevos_paises} países y {nuevos_sectores} sectores nuevos).")
        )

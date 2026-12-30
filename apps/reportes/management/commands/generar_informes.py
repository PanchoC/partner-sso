"""Genera el informe ejecutivo mensual de cada empresa activa.

    python manage.py generar_informes              # mes anterior
    python manage.py generar_informes --mes 2026-11
"""
from datetime import datetime

from django.core.management.base import BaseCommand, CommandError

from apps.reportes.servicios import generar_mensuales, nombre_periodo


class Command(BaseCommand):
    help = "Genera los informes ejecutivos mensuales (borradores para revisión, salvo publicación automática)."

    def add_arguments(self, parser):
        parser.add_argument("--mes", help="Mes a informar, en formato AAAA-MM. Por defecto, el mes anterior.")

    def handle(self, *args, mes=None, **options):
        periodo = None
        if mes:
            try:
                periodo = datetime.strptime(mes, "%Y-%m").date()
            except ValueError as error:
                raise CommandError("Use el formato AAAA-MM, por ejemplo 2026-11.") from error
        creados = generar_mensuales(periodo)
        etiqueta = nombre_periodo(creados[0].periodo) if creados else (mes or "el mes anterior")
        self.stdout.write(self.style.SUCCESS(f"Informes de {etiqueta} generados: {len(creados)}."))

"""Envía el resumen de alertas a los técnicos. Útil para probar o para programarlo sin Celery.

    python manage.py enviar_alertas
"""
from django.core.management.base import BaseCommand

from apps.proyectos.servicios import enviar_alertas


class Command(BaseCommand):
    help = "Envía a cada técnico el resumen de actividades atrasadas o por vencer y requisitos vencidos."

    def handle(self, *args, **options):
        enviados = enviar_alertas()
        self.stdout.write(self.style.SUCCESS(f"Resúmenes de alertas enviados: {enviados}."))

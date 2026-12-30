"""Tareas en segundo plano (Celery). Celery Beat las ejecuta según CELERY_BEAT_SCHEDULE."""
from celery import shared_task

from .servicios import enviar_alertas


@shared_task(name="proyectos.enviar_alertas_diarias")
def enviar_alertas_diarias():
    return enviar_alertas()

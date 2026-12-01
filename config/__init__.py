# Carga Celery al iniciar Django para que las tareas @shared_task usen esta app.
from .celery import app as celery_app

__all__ = ("celery_app",)

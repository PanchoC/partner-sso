"""Configuración de Celery (correos, alertas y reportes programados)."""
import os

from celery import Celery

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings.local")

app = Celery("partner_sso")
app.config_from_object("django.conf:settings", namespace="CELERY")
app.autodiscover_tasks()

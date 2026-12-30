from celery import shared_task

from .servicios import generar_mensuales


@shared_task(name="reportes.generar_informes_mensuales")
def generar_informes_mensuales():
    return len(generar_mensuales())

"""Carga las plantillas de proyecto desde datos/plantillas_proyecto.json.

Es idempotente: una plantilla que ya existe (por nombre) no se modifica, para respetar los
cambios hechos en el administrador.
"""
import json
from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from apps.normativa.models import Requisito
from apps.proyectos.models import PlantillaActividad, PlantillaProyecto

ARCHIVO_POR_DEFECTO = Path(settings.BASE_DIR) / "datos" / "plantillas_proyecto.json"


class Command(BaseCommand):
    help = "Carga las plantillas de cronograma iniciales (solo las que no existen)."

    def add_arguments(self, parser):
        parser.add_argument("archivo", nargs="?", default=str(ARCHIVO_POR_DEFECTO))
        parser.add_argument("--pais", default="EC", help="País de los requisitos vinculados (código ISO).")

    @transaction.atomic
    def handle(self, archivo, pais, **options):
        ruta = Path(archivo)
        if not ruta.exists():
            raise CommandError(f"No existe el archivo {ruta}")
        datos = json.loads(ruta.read_text(encoding="utf-8"))
        requisitos = {r.codigo: r for r in Requisito.objects.filter(norma__pais__codigo=pais)}

        creadas = sin_requisito = 0
        for p in datos["plantillas"]:
            plantilla, creada = PlantillaProyecto.objects.get_or_create(
                nombre=p["nombre"],
                defaults={"plan": p["plan"], "categoria": p.get("categoria", ""), "descripcion": p.get("descripcion", "")},
            )
            if not creada:
                continue
            creadas += 1
            for orden, a in enumerate(p["actividades"], start=1):
                requisito = requisitos.get(a.get("requisito"))
                if a.get("requisito") and requisito is None:
                    sin_requisito += 1
                PlantillaActividad.objects.create(
                    plantilla=plantilla, fase=a["fase"], nombre=a["nombre"], dia_inicio=a["dia_inicio"],
                    duracion_dias=a["duracion_dias"], responsable=a.get("responsable", "tecnico"),
                    requisito=requisito, orden=orden,
                )
        mensaje = f"Plantillas de proyecto: {creadas} nuevas ({PlantillaProyecto.objects.count()} en total)."
        if sin_requisito:
            mensaje += f" {sin_requisito} actividades quedaron sin requisito porque no está en el catálogo de {pais}."
        self.stdout.write(self.style.SUCCESS(mensaje))

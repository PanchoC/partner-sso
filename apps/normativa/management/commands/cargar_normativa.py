"""Carga un catálogo normativo desde un archivo JSON (por defecto, Ecuador).

Es idempotente: solo crea lo que falta y no sobrescribe requisitos ya editados, salvo que se
use --actualizar. Todos los requisitos nuevos quedan pendientes de validación técnica.

    python manage.py cargar_normativa                    # datos/normativa_ec.json
    python manage.py cargar_normativa otro_pais.json --actualizar
"""
import json
from pathlib import Path

from django.conf import settings
from django.core.management.base import BaseCommand, CommandError
from django.db import transaction

from apps.nucleo.models import Pais
from apps.normativa.models import GrupoRequisito, Norma, ReglaOrganismoParitario, Requisito

ARCHIVO_POR_DEFECTO = Path(settings.BASE_DIR) / "datos" / "normativa_ec.json"
CAMPOS_REQUISITO = [
    "descripcion", "articulo", "aplica_a", "nivel_riesgo", "ambito", "organismo_paritario",
    "vigencia_meses", "evidencia_esperada", "peso", "orden",
]


class Command(BaseCommand):
    help = "Carga normas, grupos, requisitos y reglas de organismos paritarios desde un JSON."

    def add_arguments(self, parser):
        parser.add_argument("archivo", nargs="?", default=str(ARCHIVO_POR_DEFECTO))
        parser.add_argument(
            "--actualizar", action="store_true", help="Sobrescribe los requisitos existentes con los del archivo."
        )

    @transaction.atomic
    def handle(self, archivo, actualizar=False, **options):
        ruta = Path(archivo)
        if not ruta.exists():
            raise CommandError(f"No existe el archivo {ruta}")
        datos = json.loads(ruta.read_text(encoding="utf-8"))

        try:
            pais = Pais.objects.get(codigo=datos["pais"])
        except Pais.DoesNotExist as error:
            raise CommandError(f"El país {datos['pais']} no existe. Ejecute primero cargar_catalogos.") from error

        normas = {}
        for n in datos["normas"]:
            normas[n["clave"]], _ = Norma.objects.get_or_create(
                pais=pais, tipo=n["tipo"], numero=n["numero"],
                defaults={"nombre": n["nombre"], "fecha_expedicion": n.get("fecha_expedicion")},
            )

        grupos = {}
        for g in datos["grupos"]:
            grupos[g["nombre"]], _ = GrupoRequisito.objects.get_or_create(
                nombre=g["nombre"], defaults={"orden": g.get("orden", 0)}
            )

        for regla in datos.get("reglas_organismo_paritario", []):
            ReglaOrganismoParitario.objects.get_or_create(
                pais=pais, organismo=regla["organismo"],
                defaults={"minimo_trabajadores": regla["minimo_trabajadores"], "referencia": regla.get("referencia", "")},
            )

        creados = actualizados = 0
        for r in datos["requisitos"]:
            valores = {campo: r[campo] for campo in CAMPOS_REQUISITO if campo in r}
            valores["grupo"] = grupos[r["grupo"]]
            requisito, creado = Requisito.objects.get_or_create(
                norma=normas[r["norma"]], codigo=r["codigo"], defaults={**valores, "validado": False}
            )
            if creado:
                creados += 1
            elif actualizar:
                for campo, valor in valores.items():
                    setattr(requisito, campo, valor)
                requisito.save()
                actualizados += 1

        self.stdout.write(self.style.SUCCESS(
            f"Catálogo {pais}: {creados} requisitos nuevos, {actualizados} actualizados "
            f"({Requisito.objects.filter(norma__pais=pais).count()} en total, "
            f"{Requisito.objects.filter(norma__pais=pais, validado=False).count()} pendientes de validación técnica)."
        ))

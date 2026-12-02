"""Escala de calificación y semáforo definidos por Grupo Partner Latam.

Son datos editables en el administrador; esta migración solo carga los valores iniciales.
"""
from decimal import Decimal

from django.db import migrations

ESCALA = [
    # codigo, nombre, valor, cuenta, requiere_justificacion, inicia_vigencia, color, orden
    ("cumple", "Cumple", 100, True, False, True, "#16A34A", 1),
    ("cumple-parcialmente", "Cumple parcialmente", 80, True, False, False, "#0077B0", 2),
    ("por-mejorar", "Por mejorar", 50, True, False, False, "#D97706", 3),
    ("no-cumple", "No cumple", 0, True, False, False, "#DC2626", 4),
    ("no-aplica", "No aplica", 0, False, True, False, "#9D9D9C", 5),
]

SEMAFORO = [
    ("Cumple", Decimal("100"), "#16A34A"),
    ("Cumple parcialmente", Decimal("80"), "#0077B0"),
    ("Por mejorar", Decimal("50"), "#D97706"),
    ("No cumple", Decimal("0"), "#DC2626"),
]


def cargar(apps, schema_editor):
    Nivel = apps.get_model("cumplimiento", "NivelCalificacion")
    Rango = apps.get_model("cumplimiento", "RangoSemaforo")
    for codigo, nombre, valor, cuenta, justifica, vigencia, color, orden in ESCALA:
        Nivel.objects.get_or_create(
            codigo=codigo,
            defaults=dict(
                nombre=nombre, valor=valor, cuenta_en_calculo=cuenta, requiere_justificacion=justifica,
                inicia_vigencia=vigencia, color=color, orden=orden,
            ),
        )
    for nombre, desde, color in SEMAFORO:
        Rango.objects.get_or_create(desde=desde, defaults={"nombre": nombre, "color": color})


class Migration(migrations.Migration):
    dependencies = [("cumplimiento", "0002_initial")]

    operations = [migrations.RunPython(cargar, migrations.RunPython.noop)]

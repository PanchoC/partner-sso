"""Gráficos en SVG generados en el servidor.

El mismo SVG se usa en la pantalla y en el informe PDF (WeasyPrint lo dibuja igual), así que
no hay librerías de JavaScript ni servicios externos. Especificaciones: línea de 2 px, marcas
de 8 px con anillo blanco de 2 px, cuadrícula de 1 px recesiva, líneas de referencia
discontinuas en gris secundario con su nombre y valor, y etiqueta solo en el último punto.
Cada punto lleva un <title> que el navegador muestra al pasar el cursor.
"""
from django.utils.html import escape
from django.utils.safestring import mark_safe

MESES = ["ene", "feb", "mar", "abr", "may", "jun", "jul", "ago", "sep", "oct", "nov", "dic"]
SERIE = "#0077B0"  # azul oscuro de la marca: contraste 4,9:1 sobre blanco
TEXTO = "#1D2733"
TEXTO_2 = "#5B5B5A"
REJILLA = "#E3E8ED"


def _num(valor):
    """Número con coma decimal (es-EC)."""
    texto = f"{valor:.1f}".rstrip("0").rstrip(".")
    return texto.replace(".", ",")


def etiqueta_mes(fecha):
    return f"{MESES[fecha.month - 1]} {fecha:%y}"


def linea_tendencia(serie, *, umbrales=(), ancho=680, alto=230, titulo="Cumplimiento legal"):
    """Línea de 0 a 100 % por mes. ``serie`` = [(fecha, porcentaje | None)]; None deja un hueco.

    ``umbrales`` = [(valor, nombre)] dibujados como líneas de referencia.
    """
    izq, der, arr, aba = 40, 152, 18, 30
    plot_w, plot_h = ancho - izq - der, alto - arr - aba
    n = len(serie)

    def x(i):
        return izq + (plot_w * i / (n - 1) if n > 1 else plot_w / 2)

    def y(valor):
        return arr + plot_h * (1 - float(valor) / 100)

    partes = [
        f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {ancho} {alto}" width="100%" '
        f'role="img" aria-label="{escape(titulo)}: tendencia mensual" style="font-family:Archivo,Helvetica,Arial,sans-serif">'
    ]
    for marca in (0, 25, 50, 75, 100):
        partes.append(f'<line x1="{izq}" x2="{izq + plot_w}" y1="{y(marca):.1f}" y2="{y(marca):.1f}" stroke="{REJILLA}" stroke-width="1"/>')
        partes.append(f'<text x="{izq - 8}" y="{y(marca) + 4:.1f}" text-anchor="end" font-size="11" fill="{TEXTO_2}">{marca}</text>')
    for i, (fecha, _) in enumerate(serie):
        if n <= 12 or i % 2 == (n - 1) % 2:
            partes.append(f'<text x="{x(i):.1f}" y="{alto - 9}" text-anchor="middle" font-size="11" fill="{TEXTO_2}">{etiqueta_mes(fecha)}</text>')

    # Líneas de referencia (umbrales del semáforo): bajo los datos, con nombre y número.
    for valor, nombre in umbrales:
        yy = y(valor)
        partes.append(f'<line x1="{izq}" x2="{izq + plot_w}" y1="{yy:.1f}" y2="{yy:.1f}" stroke="{TEXTO_2}" stroke-width="1.5" stroke-dasharray="6 4"/>')
        partes.append(f'<text x="{izq + plot_w + 6}" y="{yy + 4:.1f}" font-size="10.5" fill="{TEXTO_2}">{escape(nombre)} {_num(valor)} %</text>')

    # Tramos continuos (un None corta la línea) con su área tenue.
    tramos, actual = [], []
    for i, (_, valor) in enumerate(serie):
        if valor is None:
            if actual:
                tramos.append(actual)
            actual = []
        else:
            actual.append((x(i), y(valor)))
    if actual:
        tramos.append(actual)
    for tramo in tramos:
        puntos = " ".join(f"{px:.1f},{py:.1f}" for px, py in tramo)
        if len(tramo) > 1:
            base = arr + plot_h
            area = f"{tramo[0][0]:.1f},{base} {puntos} {tramo[-1][0]:.1f},{base}"
            partes.append(f'<polygon points="{area}" fill="{SERIE}" fill-opacity="0.1"/>')
            partes.append(f'<polyline points="{puntos}" fill="none" stroke="{SERIE}" stroke-width="2" stroke-linejoin="round" stroke-linecap="round"/>')

    ultimo = max((i for i, (_, v) in enumerate(serie) if v is not None), default=None)
    for i, (fecha, valor) in enumerate(serie):
        if valor is None:
            continue
        partes.append(
            f'<g><title>{etiqueta_mes(fecha)}: {_num(valor)} %</title>'
            f'<circle cx="{x(i):.1f}" cy="{y(valor):.1f}" r="10" fill="transparent"/>'
            f'<circle cx="{x(i):.1f}" cy="{y(valor):.1f}" r="4" fill="{SERIE}" stroke="#FFFFFF" stroke-width="2"/></g>'
        )
    if ultimo is not None:
        valor = serie[ultimo][1]
        # Valor final a la izquierda del último punto (no invade las etiquetas de referencia); va
        # debajo del punto si una línea de referencia pasa justo encima.
        debajo = any(0 <= float(ref) - float(valor) < 14 for ref, _ in umbrales) or float(valor) > 90
        y_texto = y(valor) + 20 if debajo else y(valor) - 10
        partes.append(f'<text x="{x(ultimo) - 8:.1f}" y="{y_texto:.1f}" text-anchor="end" font-size="12" font-weight="700" fill="{TEXTO}">{_num(valor)} %</text>')
    if ultimo is None:
        partes.append(f'<text x="{izq + plot_w / 2}" y="{arr + plot_h / 2}" text-anchor="middle" font-size="12" fill="{TEXTO_2}">Aún no hay evaluaciones registradas</text>')
    partes.append("</svg>")
    return mark_safe("".join(partes))

"""Importación y exportación del catálogo normativo en Excel.

El archivo exportado sirve como plantilla: se edita en Excel y se vuelve a importar. La
importación es «todo o nada»: si alguna fila tiene errores no se guarda ningún cambio y se
informa la fila y el problema.
"""
from dataclasses import dataclass, field
from io import BytesIO

from django.db import transaction
from openpyxl import Workbook, load_workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.worksheet.datavalidation import DataValidation

from apps.nucleo.models import Pais, Sector

from .models import GrupoRequisito, Norma, OrganismoParitario, Requisito

COLUMNAS = [
    ("pais", "País (código ISO)", 10),
    ("norma_tipo", "Tipo de norma", 16),
    ("norma_numero", "Número de norma", 18),
    ("norma_nombre", "Nombre de la norma", 40),
    ("grupo", "Grupo", 26),
    ("codigo", "Código", 14),
    ("descripcion", "Requisito", 60),
    ("articulo", "Artículo de referencia", 32),
    ("aplica_a", "Aplica a", 12),
    ("nivel_riesgo", "Nivel de riesgo", 14),
    ("sector", "Solo sector", 18),
    ("ambito", "Se evalúa", 11),
    ("organismo_paritario", "Solo sedes con", 15),
    ("vigencia_meses", "Vigencia (meses)", 10),
    ("evidencia_esperada", "Evidencia esperada", 45),
    ("peso", "Peso", 7),
    ("validado", "Validado (SI/NO)", 10),
    ("activo", "Activo (SI/NO)", 10),
]
CLAVES = [c[0] for c in COLUMNAS]

OPCIONES = {
    "norma_tipo": Norma.Tipo.values,
    "aplica_a": Requisito.AplicaA.values,
    "nivel_riesgo": Requisito.NivelRiesgo.values,
    "ambito": Requisito.Ambito.values,
    "organismo_paritario": ["", *OrganismoParitario.values],
}


def _si_no(valor):
    return "SI" if valor else "NO"


def exportar(queryset=None):
    """Devuelve los bytes de un .xlsx con el catálogo (o la plantilla vacía si no hay requisitos)."""
    queryset = queryset if queryset is not None else Requisito.objects.all()
    libro = Workbook()
    hoja = libro.active
    hoja.title = "Requisitos"
    hoja.append([titulo for _, titulo, _ in COLUMNAS])
    for celda, (_, _, ancho) in zip(hoja[1], COLUMNAS, strict=True):
        celda.font = Font(bold=True, color="FFFFFF")
        celda.fill = PatternFill("solid", fgColor="0E1A24")
        celda.alignment = Alignment(wrap_text=True, vertical="center")
        hoja.column_dimensions[celda.column_letter].width = ancho
    hoja.freeze_panes = "A2"

    for r in queryset.select_related("norma__pais", "grupo", "sector").order_by("norma__pais__codigo", "codigo"):
        hoja.append([
            r.norma.pais.codigo, r.norma.tipo, r.norma.numero, r.norma.nombre, r.grupo.nombre, r.codigo,
            r.descripcion, r.articulo, r.aplica_a, r.nivel_riesgo, r.sector.nombre if r.sector else "",
            r.ambito, r.organismo_paritario, r.vigencia_meses, r.evidencia_esperada, r.peso,
            _si_no(r.validado), _si_no(r.activo),
        ])

    # Listas desplegables para los campos con opciones fijas.
    for clave, opciones in OPCIONES.items():
        letra = hoja.cell(row=1, column=CLAVES.index(clave) + 1).column_letter
        validacion = DataValidation(type="list", formula1='"' + ",".join(o for o in opciones if o) + '"', allow_blank=True)
        hoja.add_data_validation(validacion)
        validacion.add(f"{letra}2:{letra}2000")

    ayuda = libro.create_sheet("Instrucciones")
    for linea in [
        "Cada fila es un requisito. Se identifica por País + Tipo + Número de norma + Código.",
        "Si la fila existe se actualiza; si no existe se crea. Las filas no se borran: desactívelas con Activo = NO.",
        "Si la norma o el grupo no existen se crean automáticamente.",
        "Aplica a: 1-10 | mas-10 | ambas.   Nivel de riesgo: todos | bajo | medio | alto.",
        "Se evalúa: empresa (una vez) | sede (en cada centro de trabajo).",
        "Solo sedes con: vacío | participacion | delegado | comite (solo para requisitos por sede).",
        "Vigencia (meses): vacío si no vence. Peso: número entero desde 1.",
        "Si alguna fila tiene errores no se guarda ningún cambio y se indica la fila con problemas.",
    ]:
        ayuda.append([linea])
    ayuda.column_dimensions["A"].width = 110

    salida = BytesIO()
    libro.save(salida)
    return salida.getvalue()


@dataclass
class ResultadoImportacion:
    creados: int = 0
    actualizados: int = 0
    errores: list = field(default_factory=list)

    @property
    def ok(self):
        return not self.errores


def _texto(valor):
    return "" if valor is None else str(valor).strip()


def _leer_fila(fila, numero, paises, sectores):
    datos = {clave: _texto(valor) for clave, valor in zip(CLAVES, fila, strict=False)}
    errores = []
    if not any(datos.values()):
        return None, []
    for obligatorio in ("pais", "norma_tipo", "norma_numero", "grupo", "codigo", "descripcion"):
        if not datos.get(obligatorio):
            errores.append(f"Fila {numero}: falta «{dict((c, t) for c, t, _ in COLUMNAS)[obligatorio]}».")
    datos["pais"] = datos.get("pais", "").upper()
    if datos["pais"] and datos["pais"] not in paises:
        errores.append(f"Fila {numero}: el país «{datos['pais']}» no existe en el catálogo de países.")
    for clave, opciones in OPCIONES.items():
        if datos.get(clave, "") not in opciones and not (clave != "norma_tipo" and datos.get(clave, "") == ""):
            errores.append(f"Fila {numero}: «{datos.get(clave)}» no es válido en {clave} ({', '.join(o for o in opciones if o)}).")
    if datos.get("sector") and datos["sector"] not in sectores:
        errores.append(f"Fila {numero}: el sector «{datos['sector']}» no existe.")
    if datos.get("organismo_paritario") and datos.get("ambito") != Requisito.Ambito.SEDE:
        errores.append(f"Fila {numero}: «Solo sedes con» solo se usa en requisitos que se evalúan por sede.")
    for clave, minimo in (("vigencia_meses", 1), ("peso", 1)):
        if datos.get(clave):
            try:
                datos[clave] = int(float(datos[clave]))
                if datos[clave] < minimo:
                    raise ValueError
            except ValueError:
                errores.append(f"Fila {numero}: {clave} debe ser un número entero desde {minimo}.")
        else:
            datos[clave] = None if clave == "vigencia_meses" else 1
    for clave in ("validado", "activo"):
        valor = datos.get(clave, "").upper()
        if valor not in {"", "SI", "SÍ", "NO"}:
            errores.append(f"Fila {numero}: {clave} debe ser SI o NO.")
        datos[clave] = valor in {"SI", "SÍ"} if valor else clave == "activo"
    datos["aplica_a"] = datos.get("aplica_a") or Requisito.AplicaA.AMBAS
    datos["nivel_riesgo"] = datos.get("nivel_riesgo") or Requisito.NivelRiesgo.TODOS
    datos["ambito"] = datos.get("ambito") or Requisito.Ambito.EMPRESA
    return datos, errores


def importar(archivo):
    """Importa un .xlsx con el formato de :func:`exportar`."""
    resultado = ResultadoImportacion()
    try:
        libro = load_workbook(archivo, read_only=True, data_only=True)
    except Exception:  # noqa: BLE001 - openpyxl lanza varios tipos según el archivo
        resultado.errores.append("El archivo no es un Excel (.xlsx) válido.")
        return resultado
    hoja = libro["Requisitos"] if "Requisitos" in libro.sheetnames else libro.worksheets[0]
    filas = list(hoja.iter_rows(min_row=2, values_only=True))

    paises = {p.codigo: p for p in Pais.objects.all()}
    sectores = {s.nombre: s for s in Sector.objects.all()}
    leidas = []
    vistos = set()
    for numero, fila in enumerate(filas, start=2):
        datos, errores = _leer_fila(fila, numero, paises, sectores)
        resultado.errores.extend(errores)
        if datos and not errores:
            clave = (datos["pais"], datos["norma_tipo"], datos["norma_numero"], datos["codigo"])
            if clave in vistos:
                resultado.errores.append(f"Fila {numero}: el código {datos['codigo']} está repetido para la misma norma.")
            vistos.add(clave)
            leidas.append(datos)
    if resultado.errores:
        return resultado
    if not leidas:
        resultado.errores.append("El archivo no tiene requisitos.")
        return resultado

    with transaction.atomic():
        for datos in leidas:
            norma, _ = Norma.objects.get_or_create(
                pais=paises[datos["pais"]], tipo=datos["norma_tipo"], numero=datos["norma_numero"],
                defaults={"nombre": datos["norma_nombre"] or datos["norma_numero"]},
            )
            grupo, _ = GrupoRequisito.objects.get_or_create(nombre=datos["grupo"])
            valores = {
                "grupo": grupo,
                "descripcion": datos["descripcion"],
                "articulo": datos["articulo"],
                "aplica_a": datos["aplica_a"],
                "nivel_riesgo": datos["nivel_riesgo"],
                "sector": sectores.get(datos["sector"]),
                "ambito": datos["ambito"],
                "organismo_paritario": datos["organismo_paritario"],
                "vigencia_meses": datos["vigencia_meses"],
                "evidencia_esperada": datos["evidencia_esperada"],
                "peso": datos["peso"],
                "validado": datos["validado"],
                "activo": datos["activo"],
            }
            _, creado = Requisito.objects.update_or_create(norma=norma, codigo=datos["codigo"], defaults=valores)
            if creado:
                resultado.creados += 1
            else:
                resultado.actualizados += 1
    return resultado

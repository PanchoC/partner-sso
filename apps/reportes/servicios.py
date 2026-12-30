"""Generación de reportes: informe ejecutivo PDF, matriz y cronograma en Excel, publicación y envío mensual."""
import base64
import mimetypes
from collections import defaultdict
from datetime import date, timedelta
from io import BytesIO
from pathlib import Path

from django.conf import settings
from django.contrib.staticfiles import finders
from django.core.files.base import ContentFile
from django.core.mail import send_mail
from django.template.loader import render_to_string
from django.urls import reverse
from django.utils import timezone
from django.utils.text import slugify
from openpyxl import Workbook
from openpyxl.styles import Alignment, Font, PatternFill
from openpyxl.utils import get_column_letter

from apps.cumplimiento.models import PlanAccion
from apps.cumplimiento.servicios import tablero as tablero_cumplimiento
from apps.empresas.models import Empresa
from apps.normativa.models import Requisito
from apps.proyectos.servicios import calcular_avance, destinatarios_cliente
from apps.tableros import graficos
from apps.tableros.servicios import ESTADOS_ACTIVOS, fin_de_mes, serie_mensual, umbrales_semaforo

from .models import Reporte

MESES = ["enero", "febrero", "marzo", "abril", "mayo", "junio", "julio", "agosto", "septiembre", "octubre",
         "noviembre", "diciembre"]
XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
ENCABEZADO = PatternFill("solid", fgColor="0E1A24")


def nombre_periodo(periodo):
    return f"{MESES[periodo.month - 1]} {periodo.year}"


def mes_anterior(hoy=None):
    hoy = hoy or timezone.localdate()
    primero = hoy.replace(day=1)
    return (primero - timedelta(days=1)).replace(day=1)


def corte_de(periodo, hoy=None):
    """Fecha de corte del informe: fin del mes informado, o hoy si el mes está en curso."""
    hoy = hoy or timezone.localdate()
    return min(fin_de_mes(periodo.year, periodo.month), hoy)


def _uri_archivo(ruta):
    return Path(ruta).resolve().as_uri()


def _data_uri(contenido, nombre):
    tipo = mimetypes.guess_type(nombre)[0] or "image/png"
    return f"data:{tipo};base64,{base64.b64encode(contenido).decode()}"


def _logo_cliente(empresa):
    if not empresa.logo:
        return None
    try:
        with empresa.logo.open("rb") as archivo:
            return _data_uri(archivo.read(), empresa.logo.name)
    except (FileNotFoundError, OSError):
        return None


# ------------------------------------------------------------------ Informe ejecutivo PDF


def contexto_informe(empresa, periodo, hoy=None):
    hoy = hoy or timezone.localdate()
    corte = corte_de(periodo, hoy)
    serie = serie_mensual(empresa, 12, corte)
    actual = serie[-1][1]
    anterior = serie[-2][1] if len(serie) > 1 else None
    datos = tablero_cumplimiento(empresa)
    gravedad = {"no-cumple": 0, "por-mejorar": 1, "cumple-parcialmente": 2}
    atencion = sorted(
        (f for f in datos["filas"]
         if f.vencido or (f.calificacion_id and f.calificacion.codigo in gravedad)),
        key=lambda f: (0 if f.vencido else 1, gravedad.get(f.calificacion.codigo, 3) if f.calificacion_id else 3,
                       -f.requisito.peso),
    )
    planes = defaultdict(list)
    for plan in PlanAccion.objects.filter(cumplimiento__empresa=empresa).exclude(estado=PlanAccion.Estado.CERRADO):
        planes[plan.cumplimiento_id].append(plan)
    proyectos = []
    for p in empresa.proyectos.filter(estado__in=ESTADOS_ACTIVOS):
        actividades = list(p.actividades.all())
        avance = calcular_avance(actividades, hoy)
        atrasadas = [a for a in actividades if a.estado_en(hoy) == "atrasada"]
        proyectos.append({"proyecto": p, "avance": avance, "atrasadas": atrasadas})
    from apps.cumplimiento.models import RangoSemaforo

    return {
        "empresa": empresa,
        "periodo": periodo,
        "nombre_periodo": nombre_periodo(periodo),
        "corte": corte,
        "emision": hoy,
        "porcentaje": actual,
        "semaforo": RangoSemaforo.para(actual),
        "variacion": (actual - anterior) if actual is not None and anterior is not None else None,
        "grafico": graficos.linea_tendencia(serie, umbrales=umbrales_semaforo(), ancho=700, alto=220),
        "datos": datos,
        "atencion": [(f, planes.get(f.pk, [])) for f in atencion],
        "vencimientos": [f for f in datos["filas"] if f.vence_el and f.vence_el <= hoy + timedelta(days=60)],
        "proyectos": proyectos,
        "pendientes_validacion": Requisito.objects.filter(
            pk__in={f.requisito_id for f in datos["filas"]}, validado=False
        ).count(),
        "logo_partner": _uri_archivo(finders.find("img/logo-grupo-partner-latam.png")),
        "logo_cliente": _logo_cliente(empresa),
        "fuentes": {peso: _uri_archivo(finders.find(f"fonts/archivo-latin-{peso}-normal.woff2"))
                    for peso in (400, 600, 700, 800)},
    }


def informe_ejecutivo_pdf(empresa, periodo, hoy=None):
    from weasyprint import HTML  # importación diferida: carga librerías del sistema

    html = render_to_string("reportes/informe_ejecutivo.html", contexto_informe(empresa, periodo, hoy))
    return HTML(string=html, base_url=str(settings.BASE_DIR)).write_pdf()


# ------------------------------------------------------------------ Excel


def _hoja(libro, titulo, columnas, primera=False):
    hoja = libro.active if primera else libro.create_sheet()
    hoja.title = titulo
    hoja.append([c for c, _ in columnas])
    for celda, (_, ancho) in zip(hoja[1], columnas, strict=True):
        celda.font = Font(bold=True, color="FFFFFF")
        celda.fill = ENCABEZADO
        celda.alignment = Alignment(wrap_text=True, vertical="center")
        hoja.column_dimensions[celda.column_letter].width = ancho
    hoja.freeze_panes = "A2"
    return hoja


def _cerrar(hoja):
    if hoja.max_row > 1:
        hoja.auto_filter.ref = f"A1:{get_column_letter(hoja.max_column)}{hoja.max_row}"
    for fila in hoja.iter_rows(min_row=2):
        for celda in fila:
            celda.alignment = Alignment(wrap_text=True, vertical="top")


def _a_bytes(libro):
    salida = BytesIO()
    libro.save(salida)
    return salida.getvalue()


def _porcentaje(valor):
    return float(valor) / 100 if valor is not None else None


def matriz_xlsx(empresa, hoy=None):
    hoy = hoy or timezone.localdate()
    datos = tablero_cumplimiento(empresa)
    libro = Workbook()
    resumen = _hoja(libro, "Resumen", [("Indicador", 42), ("Valor", 18), ("Semáforo", 22)], primera=True)
    g = datos["global"]
    resumen.append(["Empresa", empresa.razon_social, ""])
    resumen.append(["Fecha de emisión", hoy, ""])
    resumen.append(["Cumplimiento global", _porcentaje(g.porcentaje), g.semaforo.nombre if g.semaforo else ""])
    resumen.append(["Requisitos aplicables", g.total, ""])
    resumen.append(["Evaluados", g.evaluados, ""])
    resumen.append(["Vencidos", g.vencidos, ""])
    resumen.append(["Por vencer", g.por_vencer, ""])
    for titulo, grupo in (("Sede", datos["por_sede"]), ("Grupo", datos["por_grupo"]), ("Norma", datos["por_norma"])):
        for r in grupo:
            resumen.append([f"{titulo}: {r.nombre}", _porcentaje(r.porcentaje), r.semaforo.nombre if r.semaforo else "N/A"])
    for fila in resumen.iter_rows(min_row=2, min_col=2, max_col=2):
        for celda in fila:
            if isinstance(celda.value, float):
                celda.number_format = "0.0%"
            elif isinstance(celda.value, date):
                celda.number_format = "DD/MM/YYYY"

    columnas = [("Código", 12), ("Requisito", 55), ("Grupo", 24), ("Norma", 22), ("Artículo", 28), ("Ámbito", 22),
                ("Estado", 20), ("Valor (%)", 10), ("Peso", 7), ("Evaluado el", 13), ("Vence el", 13),
                ("Observaciones", 40), ("Evidencias", 10), ("Planes abiertos", 10), ("Validado", 10)]
    hoja = _hoja(libro, "Matriz", columnas)
    planes = defaultdict(int)
    for plan in PlanAccion.objects.filter(cumplimiento__empresa=empresa).exclude(estado=PlanAccion.Estado.CERRADO):
        planes[plan.cumplimiento_id] += 1
    for f in datos["filas"]:
        hoja.append([
            f.requisito.codigo, f.requisito.descripcion, f.requisito.grupo.nombre, str(f.requisito.norma),
            f.requisito.articulo, f.sede.nombre if f.sede else "Toda la empresa", f.estado_texto,
            None if f.excluido else f.valor_efectivo, f.requisito.peso, f.fecha_evaluacion, f.vence_el,
            f.observaciones or f.justificacion, f.num_evidencias, planes[f.pk], "Sí" if f.requisito.validado else "No",
        ])
        color = "DC2626" if f.vencido else (f.calificacion.color.lstrip("#") if f.calificacion_id else None)
        if color:
            estado = hoja.cell(row=hoja.max_row, column=7)
            estado.fill = PatternFill("solid", fgColor=color)
            estado.font = Font(color="FFFFFF", bold=True)
        for columna in (10, 11):
            hoja.cell(row=hoja.max_row, column=columna).number_format = "DD/MM/YYYY"
    _cerrar(hoja)
    return _a_bytes(libro)


def cronograma_xlsx(empresa, hoy=None):
    hoy = hoy or timezone.localdate()
    libro = Workbook()
    resumen = _hoja(libro, "Resumen", [("Proyecto", 45), ("Estado", 16), ("Inicio", 12), ("Fin", 12),
                                       ("Avance real", 12), ("Planificado", 12), ("Diferencia (pts)", 14),
                                       ("Actividades", 12), ("Atrasadas", 11)], primera=True)
    columnas = [("Proyecto", 32), ("Fase", 22), ("Actividad", 50), ("Inicio", 12), ("Fin", 12), ("Días", 7),
                ("Responsable", 22), ("Avance (%)", 11), ("Planificado hoy (%)", 13), ("Estado", 13),
                ("Requisito", 12), ("Completada el", 13)]
    hoja = _hoja(libro, "Actividades", columnas)
    nombres_estado = {"pendiente": "Pendiente", "en_curso": "En curso", "atrasada": "Atrasada", "completada": "Completada"}
    colores = {"atrasada": "DC2626", "completada": "16A34A"}
    for p in empresa.proyectos.all():
        actividades = list(p.actividades.select_related("requisito"))
        av = calcular_avance(actividades, hoy)
        resumen.append([p.nombre, p.get_estado_display(), p.fecha_inicio, av.fecha_fin, av.real / 100,
                        av.planificado / 100, av.diferencia, av.total, av.atrasadas])
        for a in actividades:
            estado = a.estado_en(hoy)
            responsable = a.get_responsable_display() + (f": {a.responsable_detalle}" if a.responsable_detalle else "")
            hoja.append([p.nombre, a.fase, a.nombre, a.fecha_inicio, a.fecha_fin, a.duracion_dias, responsable,
                         a.avance, a.avance_planificado_en(hoy), nombres_estado[estado],
                         a.requisito.codigo if a.requisito else "", a.fecha_completada])
            if estado in colores:
                celda = hoja.cell(row=hoja.max_row, column=10)
                celda.fill = PatternFill("solid", fgColor=colores[estado])
                celda.font = Font(color="FFFFFF", bold=True)
            for columna in (4, 5, 12):
                hoja.cell(row=hoja.max_row, column=columna).number_format = "DD/MM/YYYY"
    for fila in resumen.iter_rows(min_row=2):
        fila[2].number_format = fila[3].number_format = "DD/MM/YYYY"
        fila[4].number_format = fila[5].number_format = "0%"
    _cerrar(hoja)
    return _a_bytes(libro)


# ------------------------------------------------------------------ Guardar, publicar y programar

GENERADORES = {
    Reporte.Tipo.EJECUTIVO: (lambda e, periodo, hoy: informe_ejecutivo_pdf(e, periodo, hoy), "pdf", "informe-ejecutivo"),
    Reporte.Tipo.MATRIZ: (lambda e, periodo, hoy: matriz_xlsx(e, hoy), "xlsx", "matriz-cumplimiento"),
    Reporte.Tipo.CRONOGRAMA: (lambda e, periodo, hoy: cronograma_xlsx(e, hoy), "xlsx", "cronograma"),
}


def generar(empresa, tipo, periodo, *, usuario=None, automatico=False, hoy=None):
    """Genera el archivo y lo guarda en el historial de reportes de la empresa."""
    hoy = hoy or timezone.localdate()
    funcion, extension, prefijo = GENERADORES[tipo]
    contenido = funcion(empresa, periodo, hoy)
    nombre = f"{prefijo}-{slugify(empresa.razon_social)[:40]}-{periodo:%Y-%m}.{extension}"
    reporte = Reporte(empresa=empresa, tipo=tipo, periodo=periodo, nombre_archivo=nombre,
                      generado_por=usuario, automatico=automatico)
    reporte.archivo.save(nombre, ContentFile(contenido), save=False)
    reporte.save()
    return reporte


def publicar(reporte):
    """Marca el reporte como publicado y avisa por correo a los usuarios del cliente (uno por uno)."""
    destinatarios = destinatarios_cliente(reporte.empresa)
    reporte.publicado = True
    reporte.publicado_el = timezone.now()
    reporte.notificados = len(destinatarios)
    reporte.save(update_fields=["publicado", "publicado_el", "notificados"])
    if destinatarios:
        contexto = {
            "reporte": reporte,
            "nombre_periodo": nombre_periodo(reporte.periodo),
            "enlace": settings.SITIO_URL.rstrip("/") + reverse("tableros:empresa", args=[reporte.empresa_id]),
        }
        asunto = render_to_string("reportes/correo/publicado_asunto.txt", contexto).strip()
        cuerpo = render_to_string("reportes/correo/publicado.txt", contexto)
        for usuario in destinatarios:
            send_mail(asunto, cuerpo, None, [usuario.email])
    return reporte


def generar_mensuales(periodo=None, hoy=None):
    """Genera el informe ejecutivo del mes anterior para cada empresa activa con matriz.

    Si REPORTES_PUBLICAR_AUTOMATICO es False (por defecto), quedan como borradores y cada técnico
    recibe un correo para revisarlos y publicarlos. Devuelve la lista de reportes creados.
    """
    hoy = hoy or timezone.localdate()
    periodo = periodo or mes_anterior(hoy)
    creados = []
    empresas = Empresa.objects.filter(estado=Empresa.Estado.ACTIVO, cumplimientos__aplica=True).distinct()
    for empresa in empresas.select_related("tecnico_asignado"):
        if Reporte.objects.filter(empresa=empresa, tipo=Reporte.Tipo.EJECUTIVO, periodo=periodo, automatico=True).exists():
            continue
        reporte = generar(empresa, Reporte.Tipo.EJECUTIVO, periodo, automatico=True, hoy=hoy)
        if settings.REPORTES_PUBLICAR_AUTOMATICO:
            publicar(reporte)
        creados.append(reporte)

    if not settings.REPORTES_PUBLICAR_AUTOMATICO:
        por_tecnico = defaultdict(list)
        for reporte in creados:
            if reporte.empresa.tecnico_asignado and reporte.empresa.tecnico_asignado.is_active:
                por_tecnico[reporte.empresa.tecnico_asignado].append(reporte)
        for tecnico, reportes in por_tecnico.items():
            contexto = {"tecnico": tecnico, "reportes": reportes, "nombre_periodo": nombre_periodo(periodo),
                        "sitio": settings.SITIO_URL.rstrip("/")}
            send_mail(
                f"Partner SSO · {len(reportes)} informe{'s' if len(reportes) != 1 else ''} de {nombre_periodo(periodo)} para revisar",
                render_to_string("reportes/correo/para_revisar.txt", contexto), None, [tecnico.email],
            )
    return creados


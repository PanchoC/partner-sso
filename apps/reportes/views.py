from datetime import date

from django import forms
from django.contrib import messages
from django.http import FileResponse, Http404, HttpResponse
from django.shortcuts import get_object_or_404, redirect
from django.urls import reverse
from django.utils import timezone
from django.utils.text import slugify
from django.views import View
from django.views.generic import TemplateView

from apps.nucleo.formularios import EstiloFormMixin
from apps.nucleo.permisos import EmpresaEditableMixin, EmpresaVisibleMixin, puede_editar

from . import servicios
from .models import Reporte


def opciones_periodo(hoy=None, meses=12):
    hoy = hoy or timezone.localdate()
    opciones, anio, mes = [], hoy.year, hoy.month
    for _ in range(meses):
        periodo = date(anio, mes, 1)
        opciones.append((periodo.isoformat(), servicios.nombre_periodo(periodo).capitalize()))
        mes -= 1
        if mes == 0:
            anio, mes = anio - 1, 12
    return opciones


class GenerarForm(EstiloFormMixin, forms.Form):
    tipo = forms.ChoiceField(label="Reporte", choices=Reporte.Tipo.choices)
    periodo = forms.ChoiceField(label="Mes")

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        opciones = opciones_periodo()
        self.fields["periodo"].choices = opciones
        # Por defecto el mes anterior, que es el que se informa a gerencia.
        self.fields["periodo"].initial = opciones[1][0] if len(opciones) > 1 else opciones[0][0]

    def clean_periodo(self):
        return date.fromisoformat(self.cleaned_data["periodo"])


def url_reportes(empresa):
    return reverse("reportes:lista", args=[empresa.pk])


class ReportesView(EmpresaVisibleMixin, TemplateView):
    template_name = "reportes/lista.html"

    def get_context_data(self, **kwargs):
        contexto = super().get_context_data(**kwargs)
        editable = puede_editar(self.request.user, self.empresa)
        reportes = self.empresa.reportes.select_related("generado_por")
        if not editable:
            reportes = reportes.filter(publicado=True)
        contexto.update(empresa=self.empresa, reportes=reportes, puede_editar=editable,
                        form=GenerarForm() if editable else None)
        return contexto


class GenerarView(EmpresaEditableMixin, View):
    http_method_names = ["post"]

    def post(self, request, empresa_pk):
        form = GenerarForm(request.POST)
        if not form.is_valid():
            messages.error(request, "Elija un tipo de reporte y un mes válidos.")
            return redirect(url_reportes(self.empresa))
        reporte = servicios.generar(self.empresa, form.cleaned_data["tipo"], form.cleaned_data["periodo"],
                                    usuario=request.user)
        messages.success(request, f"Reporte generado: {reporte.nombre_archivo}. Revíselo y publíquelo para el cliente.")
        return redirect(url_reportes(self.empresa))


class PublicarView(EmpresaEditableMixin, View):
    http_method_names = ["post"]

    def post(self, request, empresa_pk, pk):
        reporte = get_object_or_404(self.empresa.reportes, pk=pk)
        if reporte.publicado:
            messages.info(request, "Este reporte ya estaba publicado.")
        else:
            servicios.publicar(reporte)
            if reporte.notificados:
                messages.success(request, f"Reporte publicado y enviado a {reporte.notificados} usuario(s) del cliente.")
            else:
                messages.warning(request, "Reporte publicado. El cliente aún no tiene usuarios activos para notificar.")
        return redirect(url_reportes(self.empresa))


class EliminarView(EmpresaEditableMixin, View):
    """Solo se eliminan borradores: lo publicado queda como registro de lo que vio el cliente."""

    http_method_names = ["post"]

    def post(self, request, empresa_pk, pk):
        reporte = get_object_or_404(self.empresa.reportes, pk=pk, publicado=False)
        reporte.archivo.delete(save=False)
        reporte.delete()
        messages.success(request, "Borrador eliminado.")
        return redirect(url_reportes(self.empresa))


class DescargarView(EmpresaVisibleMixin, View):
    def get(self, request, empresa_pk, pk):
        reportes = self.empresa.reportes.all()
        if not puede_editar(request.user, self.empresa):
            reportes = reportes.filter(publicado=True)  # el cliente no ve borradores
        reporte = get_object_or_404(reportes, pk=pk)
        try:
            archivo = reporte.archivo.open("rb")
        except FileNotFoundError as error:
            raise Http404("El archivo ya no está disponible.") from error
        return FileResponse(archivo, filename=reporte.nombre_archivo, as_attachment=not reporte.es_pdf)


class ExportarActualView(EmpresaVisibleMixin, View):
    """Excel con la información al momento (matriz o cronograma). Disponible también para el cliente."""

    tipos = {"matriz": servicios.matriz_xlsx, "cronograma": servicios.cronograma_xlsx}

    def get(self, request, empresa_pk, tipo):
        if tipo not in self.tipos:
            raise Http404("Tipo de exportación no válido")
        hoy = timezone.localdate()
        respuesta = HttpResponse(self.tipos[tipo](self.empresa, hoy), content_type=servicios.XLSX)
        nombre = f"{tipo}-{slugify(self.empresa.razon_social)[:40]}-{hoy:%Y%m%d}.xlsx"
        respuesta["Content-Disposition"] = f'attachment; filename="{nombre}"'
        return respuesta

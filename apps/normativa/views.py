from django import forms
from django.contrib import messages
from django.contrib.auth.mixins import LoginRequiredMixin, UserPassesTestMixin
from django.db.models import Count, Q
from django.http import HttpResponse
from django.shortcuts import redirect
from django.utils import timezone
from django.views import View
from django.views.generic import FormView, TemplateView

from apps.nucleo.formularios import EstiloFormMixin

from . import excel
from .models import Norma, ReglaOrganismoParitario, Requisito


class SuperadminRequeridoMixin(LoginRequiredMixin, UserPassesTestMixin):
    def test_func(self):
        return self.request.user.es_superadmin


class PersonalRequeridoMixin(LoginRequiredMixin, UserPassesTestMixin):
    def test_func(self):
        return self.request.user.es_personal_consultora


class CatalogoView(PersonalRequeridoMixin, TemplateView):
    """Consulta del catálogo para el personal de la consultora. La edición se hace en el administrador."""

    template_name = "normativa/catalogo.html"

    def get_context_data(self, **kwargs):
        contexto = super().get_context_data(**kwargs)
        normas = Norma.objects.select_related("pais").annotate(
            num_requisitos=Count("requisitos", filter=Q(requisitos__activo=True)),
            pendientes=Count("requisitos", filter=Q(requisitos__activo=True, requisitos__validado=False)),
        )
        contexto.update(
            normas=normas,
            requisitos=Requisito.objects.filter(activo=True).select_related("norma", "grupo", "sector"),
            pendientes=Requisito.objects.filter(activo=True, validado=False).count(),
            reglas=ReglaOrganismoParitario.objects.select_related("pais"),
        )
        return contexto


class ExportarView(PersonalRequeridoMixin, View):
    def get(self, request):
        contenido = excel.exportar()
        respuesta = HttpResponse(
            contenido, content_type="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
        )
        nombre = f"catalogo-normativo-{timezone.localdate():%Y%m%d}.xlsx"
        respuesta["Content-Disposition"] = f'attachment; filename="{nombre}"'
        return respuesta


class ImportarForm(EstiloFormMixin, forms.Form):
    archivo = forms.FileField(label="Archivo Excel (.xlsx)")

    def clean_archivo(self):
        archivo = self.cleaned_data["archivo"]
        if not archivo.name.lower().endswith(".xlsx"):
            raise forms.ValidationError("Seleccione un archivo .xlsx exportado desde la plataforma.")
        return archivo


class ImportarView(SuperadminRequeridoMixin, FormView):
    form_class = ImportarForm
    template_name = "normativa/importar.html"

    def form_valid(self, form):
        resultado = excel.importar(form.cleaned_data["archivo"])
        if not resultado.ok:
            return self.render_to_response(self.get_context_data(form=form, errores=resultado.errores))
        messages.success(
            self.request,
            f"Catálogo importado: {resultado.creados} requisito(s) nuevos y {resultado.actualizados} actualizados. "
            "Actualice la matriz de cada empresa para aplicar los cambios.",
        )
        return redirect("normativa:catalogo")

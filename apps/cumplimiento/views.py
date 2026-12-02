from django.contrib import messages
from django.core.exceptions import PermissionDenied, ValidationError
from django.http import FileResponse, Http404
from django.shortcuts import get_object_or_404, redirect
from django.urls import reverse
from django.utils import timezone
from django.views import View
from django.views.generic import TemplateView

from apps.normativa.models import GrupoRequisito
from apps.nucleo.permisos import (
    EmpresaEditableMixin,
    EmpresaVisibleMixin,
    puede_cargar_evidencias,
    puede_editar,
)

from . import servicios
from .formularios import EvaluacionForm, EvidenciaForm, FiltroMatrizForm, PlanAccionForm
from .models import Cumplimiento, Evidencia, PlanAccion


def url_requisito(cumplimiento, ancla=""):
    return reverse("cumplimiento:requisito", args=[cumplimiento.empresa_id, cumplimiento.pk]) + ancla


class MatrizView(EmpresaVisibleMixin, TemplateView):
    template_name = "cumplimiento/matriz.html"

    def get_template_names(self):
        if self.request.headers.get("HX-Request") and self.request.headers.get("HX-Target") == "tabla-matriz":
            return ["cumplimiento/_tabla.html"]
        return [self.template_name]

    def filtrar(self, filas, filtros):
        if not filtros.is_valid():
            return filas
        datos = filtros.cleaned_data
        if datos["q"]:
            texto = datos["q"].lower()
            filas = [f for f in filas if texto in f.requisito.codigo.lower() or texto in f.requisito.descripcion.lower()]
        if datos["sede"] == "empresa":
            filas = [f for f in filas if f.sede_id is None]
        elif datos["sede"]:
            filas = [f for f in filas if str(f.sede_id) == datos["sede"]]
        if datos["grupo"]:
            filas = [f for f in filas if str(f.requisito.grupo_id) == datos["grupo"]]
        estado = datos["estado"]
        if estado == "sin-evaluar":
            filas = [f for f in filas if f.calificacion_id is None]
        elif estado == "vencido":
            filas = [f for f in filas if f.vencido]
        elif estado == "por-vencer":
            filas = [f for f in filas if f.por_vencer]
        elif estado:
            filas = [f for f in filas if f.calificacion_id and f.calificacion.codigo == estado and not f.vencido]
        return filas

    def get_context_data(self, **kwargs):
        contexto = super().get_context_data(**kwargs)
        datos = servicios.tablero(self.empresa)
        grupos = GrupoRequisito.objects.filter(
            pk__in={f.requisito.grupo_id for f in datos["filas"]}
        )
        filtros = FiltroMatrizForm(self.request.GET or None, empresa=self.empresa, grupos=grupos)
        filas = self.filtrar(datos["filas"], filtros)
        secciones = servicios.agrupar(filas, lambda f: f.requisito.grupo_id, lambda f: f.requisito.grupo.nombre)
        contexto.update(
            empresa=self.empresa,
            tablero=datos,
            filtros=filtros,
            secciones=secciones,
            total_filtrado=len(filas),
            puede_editar=puede_editar(self.request.user, self.empresa),
            sin_sedes=not self.empresa.sedes.filter(activo=True).exists(),
        )
        return contexto


class ActualizarMatrizView(EmpresaEditableMixin, View):
    http_method_names = ["post"]

    def post(self, request, empresa_pk):
        resultado = servicios.generar_matriz(self.empresa)
        messages.success(
            request,
            f"Matriz actualizada: {resultado['creados']} requisito(s) nuevos, {resultado['reactivados']} reactivados "
            f"y {resultado['desactivados']} que ya no aplican.",
        )
        return redirect("cumplimiento:matriz", empresa_pk=self.empresa.pk)


class _CumplimientoMixin:
    """Carga ``self.cumplimiento`` siempre dentro de la empresa de la URL (si no, 404)."""

    def cargar(self, pk):
        self.cumplimiento = get_object_or_404(
            self.empresa.cumplimientos.select_related("requisito__norma", "requisito__grupo", "sede", "calificacion"),
            pk=pk,
        )
        return self.cumplimiento


class RequisitoView(EmpresaVisibleMixin, _CumplimientoMixin, TemplateView):
    template_name = "cumplimiento/requisito.html"

    def get_context_data(self, **kwargs):
        contexto = super().get_context_data(**kwargs)
        cumplimiento = self.cargar(kwargs["pk"])
        usuario = self.request.user
        editable = puede_editar(usuario, self.empresa)
        contexto.update(
            empresa=self.empresa,
            c=cumplimiento,
            evaluaciones=cumplimiento.evaluaciones.select_related("calificacion", "usuario"),
            evidencias=cumplimiento.evidencias.select_related("cargado_por"),
            planes=cumplimiento.planes.all(),
            puede_editar=editable,
            puede_cargar=puede_cargar_evidencias(usuario, self.empresa),
            form_evaluacion=kwargs.get("form_evaluacion")
            or EvaluacionForm(
                initial={
                    "calificacion": cumplimiento.calificacion,
                    "observaciones": cumplimiento.observaciones,
                    "justificacion": cumplimiento.justificacion,
                }
            ),
            form_evidencia=kwargs.get("form_evidencia") or EvidenciaForm(),
            form_plan=kwargs.get("form_plan") or PlanAccionForm(),
        )
        return contexto


def mostrar_requisito(request, empresa, pk, **formularios):
    """Vuelve a mostrar la ficha del requisito con un formulario con errores (respuesta 400)."""
    vista = RequisitoView()
    vista.setup(request, empresa_pk=empresa.pk, pk=pk)
    vista.empresa = empresa
    return vista.render_to_response(vista.get_context_data(pk=pk, **formularios), status=400)


class EvaluarView(EmpresaEditableMixin, _CumplimientoMixin, View):
    http_method_names = ["post"]

    def post(self, request, empresa_pk, pk):
        cumplimiento = self.cargar(pk)
        form = EvaluacionForm(request.POST)
        if form.is_valid():
            try:
                servicios.registrar_evaluacion(cumplimiento, usuario=request.user, **form.cleaned_data)
            except ValidationError as error:
                for campo, mensajes in error.message_dict.items():
                    form.add_error(campo if campo in form.fields else None, mensajes)
            else:
                messages.success(request, f"{cumplimiento.requisito.codigo}: evaluación registrada.")
                return redirect(url_requisito(cumplimiento))
        return mostrar_requisito(request, self.empresa, pk, form_evaluacion=form)


class SubirEvidenciaView(EmpresaVisibleMixin, _CumplimientoMixin, View):
    http_method_names = ["post"]

    def post(self, request, empresa_pk, pk):
        if not puede_cargar_evidencias(request.user, self.empresa):
            raise PermissionDenied("Su usuario no puede cargar evidencias.")
        cumplimiento = self.cargar(pk)
        form = EvidenciaForm(request.POST, request.FILES)
        if form.is_valid():
            evidencia = form.save(commit=False)
            evidencia.cumplimiento = cumplimiento
            evidencia.nombre_original = request.FILES["archivo"].name[:255]
            evidencia.cargado_por = request.user
            evidencia.save()
            messages.success(request, f"Evidencia «{evidencia.nombre_original}» cargada.")
            return redirect(url_requisito(cumplimiento, "#evidencias"))
        return mostrar_requisito(request, self.empresa, pk, form_evidencia=form)


class EliminarEvidenciaView(EmpresaEditableMixin, View):
    http_method_names = ["post"]

    def post(self, request, empresa_pk, pk):
        evidencia = get_object_or_404(
            Evidencia.objects.select_related("cumplimiento"), pk=pk, cumplimiento__empresa=self.empresa
        )
        cumplimiento = evidencia.cumplimiento
        evidencia.archivo.delete(save=False)
        evidencia.delete()
        messages.success(request, "Evidencia eliminada.")
        return redirect(url_requisito(cumplimiento, "#evidencias"))


class DescargarEvidenciaView(EmpresaVisibleMixin, View):
    """Única forma de obtener un archivo de evidencia: verifica antes el acceso a la empresa."""

    def get(self, request, empresa_pk, pk):
        evidencia = get_object_or_404(Evidencia, pk=pk, cumplimiento__empresa=self.empresa)
        try:
            archivo = evidencia.archivo.open("rb")
        except FileNotFoundError as error:
            raise Http404("El archivo ya no está disponible.") from error
        return FileResponse(archivo, filename=evidencia.nombre_original, as_attachment="descargar" in request.GET)


class CrearPlanView(EmpresaEditableMixin, _CumplimientoMixin, View):
    http_method_names = ["post"]

    def post(self, request, empresa_pk, pk):
        cumplimiento = self.cargar(pk)
        form = PlanAccionForm(request.POST)
        if form.is_valid():
            plan = form.save(commit=False)
            plan.cumplimiento = cumplimiento
            plan.save()
            messages.success(request, "Plan de acción registrado.")
            return redirect(url_requisito(cumplimiento, "#planes"))
        return mostrar_requisito(request, self.empresa, pk, form_plan=form)


class EstadoPlanView(EmpresaEditableMixin, View):
    http_method_names = ["post"]

    def post(self, request, empresa_pk, pk):
        plan = get_object_or_404(PlanAccion.objects.select_related("cumplimiento"), pk=pk, cumplimiento__empresa=self.empresa)
        estado = request.POST.get("estado")
        if estado not in PlanAccion.Estado.values:
            raise Http404("Estado no válido")
        plan.estado = estado
        plan.fecha_cierre = timezone.localdate() if estado == PlanAccion.Estado.CERRADO else None
        plan.save()
        messages.success(request, f"Plan de acción: {plan.get_estado_display().lower()}.")
        return redirect(url_requisito(plan.cumplimiento, "#planes"))

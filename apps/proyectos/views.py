from django.contrib import messages
from django.http import FileResponse, Http404
from django.shortcuts import get_object_or_404, redirect
from django.urls import reverse
from django.utils import timezone
from django.views import View
from django.views.generic import FormView, TemplateView

from apps.nucleo.permisos import EmpresaEditableMixin, EmpresaVisibleMixin, puede_editar

from . import servicios
from .formularios import (
    ActividadForm,
    AdjuntoForm,
    AvanceRapidoForm,
    ComentarioForm,
    NuevoProyectoForm,
    ProyectoForm,
    PublicarAvanceForm,
)
from .models import Actividad, AdjuntoActividad, Proyecto


def url_proyecto(proyecto, ancla=""):
    return reverse("proyectos:detalle", args=[proyecto.empresa_id, proyecto.pk]) + ancla


def url_actividad(actividad):
    return reverse("proyectos:actividad", args=[actividad.proyecto.empresa_id, actividad.proyecto_id, actividad.pk])


class _ProyectoMixin:
    """Carga ``self.proyecto`` (y la actividad) siempre dentro de la empresa de la URL: si no, 404."""

    def cargar_proyecto(self, proyecto_pk):
        self.proyecto = get_object_or_404(self.empresa.proyectos, pk=proyecto_pk)
        return self.proyecto

    def cargar_actividad(self, proyecto_pk, pk):
        self.cargar_proyecto(proyecto_pk)
        self.actividad = get_object_or_404(self.proyecto.actividades.select_related("requisito"), pk=pk)
        return self.actividad


class ProyectosView(EmpresaVisibleMixin, TemplateView):
    template_name = "proyectos/lista.html"

    def get_context_data(self, **kwargs):
        contexto = super().get_context_data(**kwargs)
        proyectos = [
            (p, servicios.calcular_avance(p.actividades.all())) for p in self.empresa.proyectos.all()
        ]
        contexto.update(empresa=self.empresa, proyectos=proyectos,
                        puede_editar=puede_editar(self.request.user, self.empresa))
        return contexto


class NuevoProyectoView(EmpresaEditableMixin, FormView):
    template_name = "empresas/formulario.html"
    form_class = NuevoProyectoForm

    def get_form_kwargs(self):
        return {**super().get_form_kwargs(), "empresa": self.empresa}

    def form_valid(self, form):
        proyecto, omitidas = servicios.crear_desde_plantilla(empresa=self.empresa, **form.cleaned_data)
        texto = f"Proyecto creado con {proyecto.actividades.count()} actividades."
        if omitidas:
            texto += f" Se omitieron {len(omitidas)} porque su requisito no aplica a la empresa."
        messages.success(self.request, texto)
        return redirect(url_proyecto(proyecto))

    def get_context_data(self, **kwargs):
        contexto = super().get_context_data(**kwargs)
        sin_plantillas = not contexto["form"].fields["plantilla"].queryset.exists()
        contexto.update(
            empresa=self.empresa,
            titulo="Nuevo proyecto",
            descripcion=(
                "No hay plantillas activas para el plan y el tamaño de esta empresa. Créelas en Configuración → "
                "Plantillas de proyecto." if sin_plantillas else
                f"El cronograma se genera desde la plantilla para el plan «{self.empresa.get_plan_display()}». "
                "Las actividades de requisitos que no aplican a la empresa se omiten."
            ),
            cancelar_url=reverse("proyectos:lista", args=[self.empresa.pk]),
            texto_boton="Crear proyecto",
        )
        return contexto


class ProyectoView(EmpresaVisibleMixin, _ProyectoMixin, TemplateView):
    template_name = "proyectos/detalle.html"

    def get_context_data(self, **kwargs):
        contexto = super().get_context_data(**kwargs)
        proyecto = self.cargar_proyecto(kwargs["proyecto_pk"])
        hoy = timezone.localdate()
        actividades = list(proyecto.actividades.select_related("requisito"))
        estado = self.request.GET.get("estado", "")
        if estado in Actividad.Estado.values:
            visibles = [a for a in actividades if a.estado_en(hoy) == estado]
        else:
            estado, visibles = "", actividades
        vista = "gantt" if self.request.GET.get("vista") == "gantt" else "lista"
        editable = puede_editar(self.request.user, self.empresa)
        contexto.update(
            empresa=self.empresa,
            proyecto=proyecto,
            avance=servicios.calcular_avance(actividades, hoy),
            fases=servicios.avance_por_fase(visibles, hoy),
            gantt=servicios.gantt(proyecto, visibles, hoy) if vista == "gantt" else None,
            vista=vista,
            estado=estado,
            estados=Actividad.Estado.choices,
            hoy=hoy,
            puede_editar=editable,
            publicados=proyecto.avances_publicados.select_related("publicado_por")[:5],
            form_publicar=PublicarAvanceForm() if editable else None,
        )
        return contexto


class EditarProyectoView(EmpresaEditableMixin, _ProyectoMixin, FormView):
    template_name = "empresas/formulario.html"
    form_class = ProyectoForm

    def get_form_kwargs(self):
        return {**super().get_form_kwargs(), "instance": self.cargar_proyecto(self.kwargs["proyecto_pk"])}

    def form_valid(self, form):
        form.save()
        messages.success(self.request, "Proyecto actualizado.")
        return redirect(url_proyecto(self.proyecto))

    def get_context_data(self, **kwargs):
        contexto = super().get_context_data(**kwargs)
        contexto.update(empresa=self.empresa, titulo="Editar proyecto", cancelar_url=url_proyecto(self.proyecto))
        return contexto


class ActividadView(EmpresaVisibleMixin, _ProyectoMixin, TemplateView):
    template_name = "proyectos/actividad.html"

    def get_context_data(self, **kwargs):
        contexto = super().get_context_data(**kwargs)
        actividad = self.cargar_actividad(kwargs["proyecto_pk"], kwargs["pk"])
        editable = puede_editar(self.request.user, self.empresa)
        requisito_fila = None
        if actividad.requisito_id:
            requisito_fila = self.empresa.cumplimientos.filter(requisito_id=actividad.requisito_id, aplica=True).first()
        contexto.update(
            empresa=self.empresa,
            proyecto=self.proyecto,
            a=actividad,
            planificado=actividad.avance_planificado_en(timezone.localdate()),
            requisito_fila=requisito_fila,
            comentarios=actividad.comentarios.select_related("autor"),
            adjuntos=actividad.adjuntos.select_related("cargado_por"),
            puede_editar=editable,
            form=kwargs.get("form") or (ActividadForm(instance=actividad) if editable else None),
            form_comentario=ComentarioForm() if editable else None,
            form_adjunto=kwargs.get("form_adjunto") or (AdjuntoForm() if editable else None),
        )
        return contexto


def mostrar_actividad(request, vista_padre, **formularios):
    vista = ActividadView()
    vista.setup(request, empresa_pk=vista_padre.empresa.pk, proyecto_pk=vista_padre.proyecto.pk,
                pk=vista_padre.actividad.pk)
    vista.empresa = vista_padre.empresa
    contexto = vista.get_context_data(proyecto_pk=vista_padre.proyecto.pk, pk=vista_padre.actividad.pk, **formularios)
    return vista.render_to_response(contexto, status=400)


class EditarActividadView(EmpresaEditableMixin, _ProyectoMixin, View):
    http_method_names = ["post"]

    def post(self, request, empresa_pk, proyecto_pk, pk):
        actividad = self.cargar_actividad(proyecto_pk, pk)
        form = ActividadForm(request.POST, instance=actividad)
        if form.is_valid():
            form.save()
            messages.success(request, "Actividad actualizada.")
            return redirect(url_actividad(actividad))
        return mostrar_actividad(request, self, form=form)


class NuevaActividadView(EmpresaEditableMixin, _ProyectoMixin, FormView):
    template_name = "empresas/formulario.html"
    form_class = ActividadForm

    def get_initial(self):
        proyecto = self.cargar_proyecto(self.kwargs["proyecto_pk"])
        hoy = max(timezone.localdate(), proyecto.fecha_inicio)
        return {"fecha_inicio": hoy, "fecha_fin": hoy}

    def form_valid(self, form):
        actividad = form.save(commit=False)
        actividad.proyecto = self.cargar_proyecto(self.kwargs["proyecto_pk"])
        actividad.save()
        messages.success(self.request, "Actividad agregada al cronograma.")
        return redirect(url_proyecto(self.proyecto))

    def get_context_data(self, **kwargs):
        contexto = super().get_context_data(**kwargs)
        proyecto = self.cargar_proyecto(self.kwargs["proyecto_pk"])
        contexto.update(empresa=self.empresa, titulo=f"Nueva actividad · {proyecto.nombre}",
                        cancelar_url=url_proyecto(proyecto))
        return contexto


class EliminarActividadView(EmpresaEditableMixin, _ProyectoMixin, View):
    http_method_names = ["post"]

    def post(self, request, empresa_pk, proyecto_pk, pk):
        actividad = self.cargar_actividad(proyecto_pk, pk)
        for adjunto in actividad.adjuntos.all():
            adjunto.archivo.delete(save=False)
        actividad.delete()
        messages.success(request, f"Actividad «{actividad.nombre}» eliminada.")
        return redirect(url_proyecto(self.proyecto))


class AvanceRapidoView(EmpresaEditableMixin, _ProyectoMixin, View):
    """Actualiza el % de avance desde la lista del cronograma (botones rápidos)."""

    http_method_names = ["post"]

    def post(self, request, empresa_pk, proyecto_pk, pk):
        actividad = self.cargar_actividad(proyecto_pk, pk)
        form = AvanceRapidoForm(request.POST)
        if not form.is_valid():
            raise Http404("Avance no válido")
        actividad.avance = form.cleaned_data["avance"]
        actividad.save()
        messages.success(request, f"«{actividad.nombre}»: avance {actividad.avance} %.")
        return redirect(url_proyecto(self.proyecto, f"#actividad-{actividad.pk}"))


class ComentarView(EmpresaEditableMixin, _ProyectoMixin, View):
    http_method_names = ["post"]

    def post(self, request, empresa_pk, proyecto_pk, pk):
        actividad = self.cargar_actividad(proyecto_pk, pk)
        form = ComentarioForm(request.POST)
        if form.is_valid():
            actividad.comentarios.create(autor=request.user, texto=form.cleaned_data["texto"])
            messages.success(request, "Comentario agregado.")
        return redirect(url_actividad(actividad) + "#comentarios")


class AdjuntarView(EmpresaEditableMixin, _ProyectoMixin, View):
    http_method_names = ["post"]

    def post(self, request, empresa_pk, proyecto_pk, pk):
        actividad = self.cargar_actividad(proyecto_pk, pk)
        form = AdjuntoForm(request.POST, request.FILES)
        if form.is_valid():
            adjunto = form.save(commit=False)
            adjunto.actividad = actividad
            adjunto.nombre_original = request.FILES["archivo"].name[:255]
            adjunto.cargado_por = request.user
            adjunto.save()
            messages.success(request, f"Archivo «{adjunto.nombre_original}» adjuntado.")
            return redirect(url_actividad(actividad) + "#adjuntos")
        return mostrar_actividad(request, self, form_adjunto=form)


class DescargarAdjuntoView(EmpresaVisibleMixin, View):
    def get(self, request, empresa_pk, pk):
        adjunto = get_object_or_404(AdjuntoActividad, pk=pk, actividad__proyecto__empresa=self.empresa)
        try:
            archivo = adjunto.archivo.open("rb")
        except FileNotFoundError as error:
            raise Http404("El archivo ya no está disponible.") from error
        return FileResponse(archivo, filename=adjunto.nombre_original, as_attachment="descargar" in request.GET)


class PublicarAvanceView(EmpresaEditableMixin, _ProyectoMixin, View):
    http_method_names = ["post"]

    def post(self, request, empresa_pk, proyecto_pk):
        proyecto = self.cargar_proyecto(proyecto_pk)
        form = PublicarAvanceForm(request.POST)
        if not form.is_valid():
            messages.error(request, "Escriba un resumen para el cliente antes de publicar.")
            return redirect(url_proyecto(proyecto, "#publicar"))
        publicado = servicios.publicar_avance(proyecto, resumen=form.cleaned_data["resumen"], usuario=request.user)
        if publicado.notificados:
            messages.success(request, f"Avance publicado y enviado por correo a {publicado.notificados} usuario(s) del cliente.")
        else:
            messages.warning(request, "Avance publicado. El cliente aún no tiene usuarios activos, así que no se envió ningún correo.")
        return redirect(url_proyecto(proyecto, "#novedades"))

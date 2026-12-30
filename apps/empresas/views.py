from django.contrib import messages
from django.core.exceptions import ValidationError
from django.db.models import Count, Q
from django.shortcuts import get_object_or_404, redirect
from django.urls import reverse
from django.views import View
from django.views.generic import CreateView, DeleteView, FormView, ListView, TemplateView, UpdateView

from apps.cuentas.formularios import InvitacionForm
from apps.cuentas.servicios import enviar_invitacion, invitar_usuario_cliente
from apps.cumplimiento.servicios import calcular, filas_de, generar_matriz
from apps.proyectos.servicios import calcular_avance
from apps.nucleo.permisos import (
    EmpresaEditableMixin,
    EmpresaVisibleMixin,
    PersonalConsultoraRequeridoMixin,
    puede_editar,
)

from .formularios import CentroTrabajoForm, ContactoForm, EmpresaForm, FiltroEmpresasForm
from .models import CentroTrabajo, Contacto, Empresa


def url_detalle(empresa, ancla=""):
    return reverse("empresas:detalle", args=[empresa.pk]) + ancla


# ---------------------------------------------------------------- Empresas


class EmpresaListView(PersonalConsultoraRequeridoMixin, ListView):
    """Listado para el personal de la consultora, con filtros (se actualiza con HTMX)."""

    template_name = "empresas/lista.html"
    context_object_name = "empresas"
    paginate_by = 25

    def get_queryset(self):
        consulta = (
            Empresa.objects.visibles_para(self.request.user)
            .select_related("pais", "sector", "tecnico_asignado")
            .annotate(num_sedes=Count("sedes", distinct=True))
            .order_by("razon_social")
        )
        self.filtros = FiltroEmpresasForm(self.request.GET or None)
        if self.filtros.is_valid():
            datos = self.filtros.cleaned_data
            if datos.get("q"):
                texto = datos["q"]
                consulta = consulta.filter(
                    Q(razon_social__icontains=texto)
                    | Q(nombre_comercial__icontains=texto)
                    | Q(identificacion_fiscal__icontains=texto)
                )
            for campo in ("pais", "categoria", "plan", "estado"):
                if datos.get(campo):
                    consulta = consulta.filter(**{campo: datos[campo]})
        return consulta

    def get_template_names(self):
        if self.request.headers.get("HX-Request"):
            return ["empresas/_tabla.html"]
        return [self.template_name]

    def get_context_data(self, **kwargs):
        contexto = super().get_context_data(**kwargs)
        contexto["filtros"] = self.filtros
        return contexto


class EmpresaDetailView(EmpresaVisibleMixin, TemplateView):
    template_name = "empresas/detalle.html"

    def get_context_data(self, **kwargs):
        contexto = super().get_context_data(**kwargs)
        empresa = self.empresa
        usuario = self.request.user
        contexto.update(
            empresa=empresa,
            sedes=empresa.sedes.all(),
            contactos=empresa.contactos.all(),
            puede_editar=puede_editar(usuario, empresa),
            cumplimiento=calcular(filas_de(empresa)),
            proyectos=[
                (p, calcular_avance(p.actividades.all()))
                for p in empresa.proyectos.exclude(estado="finalizado")[:3]
            ],
            accesos=(
                empresa.accesos.select_related("usuario").order_by("-activo", "usuario__email")
                if usuario.es_personal_consultora
                else None
            ),
        )
        return contexto


class EmpresaCreateView(PersonalConsultoraRequeridoMixin, CreateView):
    model = Empresa
    form_class = EmpresaForm
    template_name = "empresas/formulario.html"

    def get_form_kwargs(self):
        kwargs = super().get_form_kwargs()
        kwargs["usuario"] = self.request.user
        return kwargs

    def form_valid(self, form):
        if self.request.user.es_tecnico and form.instance.tecnico_asignado is None:
            form.instance.tecnico_asignado = self.request.user
        messages.success(self.request, "Empresa registrada.")
        respuesta = super().form_valid(form)
        generar_matriz(self.object)
        return respuesta

    def get_success_url(self):
        return url_detalle(self.object)

    def get_context_data(self, **kwargs):
        contexto = super().get_context_data(**kwargs)
        contexto.update(titulo="Nueva empresa cliente", cancelar_url=reverse("empresas:lista"))
        return contexto


class EmpresaUpdateView(EmpresaEditableMixin, UpdateView):
    form_class = EmpresaForm
    template_name = "empresas/formulario.html"

    def get_object(self, queryset=None):
        return self.empresa

    def get_form_kwargs(self):
        kwargs = super().get_form_kwargs()
        kwargs["usuario"] = self.request.user
        return kwargs

    def form_valid(self, form):
        messages.success(self.request, "Datos de la empresa actualizados.")
        respuesta = super().form_valid(form)
        # La categoría, el riesgo o el sector pueden cambiar qué requisitos aplican.
        generar_matriz(self.empresa)
        return respuesta

    def get_success_url(self):
        return url_detalle(self.empresa)

    def get_context_data(self, **kwargs):
        contexto = super().get_context_data(**kwargs)
        contexto.update(titulo="Editar empresa", empresa=self.empresa, cancelar_url=url_detalle(self.empresa))
        return contexto


# ------------------------------------------------- Sedes y contactos


class _SubrecursoMixin(EmpresaEditableMixin):
    """Base para sedes y contactos: siempre se consultan dentro de la empresa de la URL."""

    relacion = ""
    ancla = ""
    titulo = ""
    mensaje = ""
    template_name = "empresas/formulario.html"

    def get_queryset(self):
        return getattr(self.empresa, self.relacion).all()

    def get_success_url(self):
        return url_detalle(self.empresa, self.ancla)

    def get_context_data(self, **kwargs):
        contexto = super().get_context_data(**kwargs)
        contexto.update(empresa=self.empresa, titulo=self.titulo, cancelar_url=url_detalle(self.empresa, self.ancla))
        return contexto


class _SubrecursoFormMixin(_SubrecursoMixin):
    def form_valid(self, form):
        form.instance.empresa = self.empresa
        messages.success(self.request, self.mensaje)
        respuesta = super().form_valid(form)
        if self.relacion == "sedes":
            # Una sede nueva o con otro número de trabajadores cambia los requisitos por sede.
            generar_matriz(self.empresa)
        return respuesta


class _SubrecursoEliminarMixin(_SubrecursoMixin):
    template_name = "empresas/confirmar_eliminar.html"

    def form_valid(self, form):
        messages.success(self.request, self.mensaje)
        respuesta = super().form_valid(form)
        if self.relacion == "sedes":
            generar_matriz(self.empresa)
        return respuesta


class SedeCrearView(_SubrecursoFormMixin, CreateView):
    model = CentroTrabajo
    form_class = CentroTrabajoForm
    relacion, ancla, titulo, mensaje = "sedes", "#sedes", "Nueva sede", "Sede registrada."


class SedeEditarView(_SubrecursoFormMixin, UpdateView):
    form_class = CentroTrabajoForm
    relacion, ancla, titulo, mensaje = "sedes", "#sedes", "Editar sede", "Sede actualizada."


class SedeEliminarView(_SubrecursoEliminarMixin, DeleteView):
    relacion, ancla, titulo, mensaje = "sedes", "#sedes", "Eliminar sede", "Sede eliminada."


class ContactoCrearView(_SubrecursoFormMixin, CreateView):
    model = Contacto
    form_class = ContactoForm
    relacion, ancla, titulo, mensaje = "contactos", "#contactos", "Nuevo contacto", "Contacto registrado."


class ContactoEditarView(_SubrecursoFormMixin, UpdateView):
    form_class = ContactoForm
    relacion, ancla, titulo, mensaje = "contactos", "#contactos", "Editar contacto", "Contacto actualizado."


class ContactoEliminarView(_SubrecursoEliminarMixin, DeleteView):
    relacion, ancla, titulo, mensaje = "contactos", "#contactos", "Eliminar contacto", "Contacto eliminado."


# ------------------------------------------------- Accesos de clientes


class InvitarClienteView(EmpresaEditableMixin, FormView):
    form_class = InvitacionForm
    template_name = "empresas/formulario.html"

    def form_valid(self, form):
        try:
            usuario, es_nuevo = invitar_usuario_cliente(
                empresa=self.empresa, invitado_por=self.request.user, **form.cleaned_data
            )
        except ValidationError as error:
            form.add_error("email", error)
            return self.form_invalid(form)
        texto = "Invitación enviada" if es_nuevo else "Acceso otorgado y enlace enviado"
        messages.success(self.request, f"{texto} a {usuario.email}.")
        return redirect(url_detalle(self.empresa, "#accesos"))

    def get_context_data(self, **kwargs):
        contexto = super().get_context_data(**kwargs)
        contexto.update(
            empresa=self.empresa,
            titulo="Invitar usuario cliente",
            descripcion=(
                "El usuario recibirá un correo con un enlace seguro para crear su propia contraseña. "
                "Tendrá acceso de solo lectura a esta empresa."
            ),
            cancelar_url=url_detalle(self.empresa, "#accesos"),
            texto_boton="Enviar invitación",
        )
        return contexto


class _AccionAccesoView(EmpresaEditableMixin, View):
    http_method_names = ["post"]

    def post(self, request, empresa_pk, pk):
        acceso = get_object_or_404(self.empresa.accesos.select_related("usuario"), pk=pk)
        self.ejecutar(acceso)
        return redirect(url_detalle(self.empresa, "#accesos"))


class RevocarAccesoView(_AccionAccesoView):
    def ejecutar(self, acceso):
        acceso.activo = False
        acceso.save(update_fields=["activo", "actualizado"])
        messages.success(self.request, f"Acceso de {acceso.usuario.email} revocado.")


class ReenviarInvitacionView(_AccionAccesoView):
    def ejecutar(self, acceso):
        if not acceso.activo:
            acceso.activo = True
            acceso.save(update_fields=["activo", "actualizado"])
        enviar_invitacion(acceso.usuario, self.empresa)
        messages.success(self.request, f"Enlace enviado nuevamente a {acceso.usuario.email}.")

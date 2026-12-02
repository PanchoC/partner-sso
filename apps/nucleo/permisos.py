"""Reglas de acceso de la plataforma.

Principio: toda vista que muestra datos de una empresa obtiene la empresa a través de
``Empresa.objects.visibles_para(usuario)``. Si la empresa no es visible para el usuario
la respuesta es 404, de modo que ni siquiera se revela que existe.
"""
from django.contrib.auth.mixins import LoginRequiredMixin, UserPassesTestMixin
from django.core.exceptions import PermissionDenied
from django.shortcuts import get_object_or_404


def empresas_visibles(usuario):
    from apps.empresas.models import Empresa

    return Empresa.objects.visibles_para(usuario)


def puede_ver(usuario, empresa):
    return empresas_visibles(usuario).filter(pk=empresa.pk).exists()


def puede_editar(usuario, empresa):
    """Superadministrador: todo. Técnico: sus empresas. Cliente: solo lectura en esta etapa."""
    if not usuario.is_authenticated:
        return False
    if usuario.es_superadmin:
        return True
    if usuario.es_tecnico:
        return puede_ver(usuario, empresa)
    return False


def puede_cargar_evidencias(usuario, empresa):
    """El personal que edita la empresa, o el cliente si la empresa lo tiene habilitado (fase futura)."""
    if puede_editar(usuario, empresa):
        return True
    return bool(
        usuario.is_authenticated
        and usuario.es_cliente
        and empresa.cliente_puede_cargar_evidencias
        and puede_ver(usuario, empresa)
    )


class PersonalConsultoraRequeridoMixin(LoginRequiredMixin, UserPassesTestMixin):
    """Vistas exclusivas del personal de Grupo Partner Latam (superadmin y técnicos)."""

    def test_func(self):
        return self.request.user.es_personal_consultora


class EmpresaVisibleMixin(LoginRequiredMixin):
    """Carga ``self.empresa`` desde la URL solo si el usuario puede verla (si no, 404)."""

    empresa_url_kwarg = "empresa_pk"
    requiere_edicion = False

    def dispatch(self, request, *args, **kwargs):
        if not request.user.is_authenticated:
            return self.handle_no_permission()
        self.empresa = get_object_or_404(
            empresas_visibles(request.user), pk=kwargs[self.empresa_url_kwarg]
        )
        if self.requiere_edicion and not puede_editar(request.user, self.empresa):
            raise PermissionDenied("Su usuario tiene acceso de solo lectura.")
        return super().dispatch(request, *args, **kwargs)


class EmpresaEditableMixin(EmpresaVisibleMixin):
    """Igual que EmpresaVisibleMixin, pero además exige permiso de edición (si no, 403)."""

    requiere_edicion = True

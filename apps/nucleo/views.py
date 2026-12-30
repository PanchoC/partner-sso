from django.contrib.auth.decorators import login_required
from django.db import connection
from django.http import Http404, JsonResponse
from django.shortcuts import get_object_or_404, redirect, render
from django.views.decorators.http import require_POST

from .middleware import CLAVE_SESION
from .permisos import empresas_visibles


@login_required
def inicio(request):
    """Punto de entrada tras iniciar sesión: cada rol va a su pantalla principal."""
    if request.user.es_personal_consultora:
        return redirect("tableros:consultora")
    if request.empresa_activa is not None:
        return redirect("tableros:empresa", empresa_pk=request.empresa_activa.pk)
    return render(request, "nucleo/sin_empresa.html")


@login_required
@require_POST
def seleccionar_empresa(request):
    """Cambia la empresa activa (usuarios con acceso a varias empresas)."""
    try:
        empresa_id = int(request.POST.get("empresa", ""))
    except ValueError as error:
        raise Http404("Empresa no válida") from error
    empresa = get_object_or_404(empresas_visibles(request.user), pk=empresa_id)
    request.session[CLAVE_SESION] = empresa.pk
    return redirect("tableros:empresa", empresa_pk=empresa.pk)


def salud(request):
    """Estado del servicio, para el monitoreo en la nube."""
    try:
        connection.ensure_connection()
    except Exception:  # noqa: BLE001
        return JsonResponse({"estado": "error", "base_de_datos": "sin conexión"}, status=503)
    return JsonResponse({"estado": "ok"})

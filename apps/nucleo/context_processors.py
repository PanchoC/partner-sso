from django.conf import settings


def plataforma(request):
    contexto = {"PLATAFORMA_NOMBRE": settings.PLATAFORMA_NOMBRE}
    usuario = getattr(request, "user", None)
    if usuario is not None and usuario.is_authenticated and usuario.es_cliente:
        from apps.empresas.models import Empresa

        # Lista para el selector de empresa (solo se muestra si tiene más de una).
        contexto["empresas_usuario"] = list(
            Empresa.objects.visibles_para(usuario).order_by("razon_social").only("id", "razon_social")
        )
    return contexto

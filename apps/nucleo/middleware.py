"""Empresa activa del usuario.

Un mismo gerente puede tener acceso a varias empresas (grupos empresariales). La empresa
elegida en el selector se guarda en la sesión y queda disponible como
``request.empresa_activa``. Siempre se valida contra las empresas visibles del usuario.
"""

CLAVE_SESION = "empresa_activa_id"


class EmpresaActivaMiddleware:
    def __init__(self, get_response):
        self.get_response = get_response

    def __call__(self, request):
        request.empresa_activa = None
        usuario = getattr(request, "user", None)
        if usuario is not None and usuario.is_authenticated:
            from apps.empresas.models import Empresa

            visibles = Empresa.objects.visibles_para(usuario)
            empresa_id = request.session.get(CLAVE_SESION)
            empresa = visibles.filter(pk=empresa_id).first() if empresa_id else None
            if empresa is None and usuario.es_cliente:
                empresa = visibles.order_by("razon_social").first()
                if empresa is not None:
                    request.session[CLAVE_SESION] = empresa.pk
            request.empresa_activa = empresa
        return self.get_response(request)

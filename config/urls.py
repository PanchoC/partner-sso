from django.conf import settings
from django.conf.urls.static import static
from django.contrib import admin
from django.urls import include, path

admin.site.site_header = "Grupo Partner Latam · Administración"
admin.site.site_title = "Partner SSO"
admin.site.index_title = "Configuración de la plataforma"

urlpatterns = [
    path("admin/", admin.site.urls),
    path("cuentas/", include("apps.cuentas.urls")),
    path("empresas/", include("apps.empresas.urls")),
    path("", include("apps.nucleo.urls")),
]

if settings.DEBUG:
    urlpatterns += static(settings.MEDIA_URL, document_root=settings.MEDIA_ROOT)

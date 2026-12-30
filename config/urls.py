from django.contrib import admin
from django.urls import include, path

admin.site.site_header = "Grupo Partner Latam · Administración"
admin.site.site_title = "Partner SSO"
admin.site.index_title = "Configuración de la plataforma"

urlpatterns = [
    path("admin/", admin.site.urls),
    path("cuentas/", include("apps.cuentas.urls")),
    path("empresas/<int:empresa_pk>/cumplimiento/", include("apps.cumplimiento.urls")),
    path("empresas/<int:empresa_pk>/proyectos/", include("apps.proyectos.urls")),
    path("empresas/<int:empresa_pk>/reportes/", include("apps.reportes.urls")),
    path("", include("apps.tableros.urls")),
    path("empresas/", include("apps.empresas.urls")),
    path("normativa/", include("apps.normativa.urls")),
    path("", include("apps.nucleo.urls")),
]

# Los archivos de /media/ no se publican: las evidencias se descargan con control de acceso.

from django.contrib import admin

from .models import Reporte


@admin.register(Reporte)
class ReporteAdmin(admin.ModelAdmin):
    list_display = ("empresa", "tipo", "periodo", "automatico", "publicado", "notificados", "generado_por", "creado")
    list_filter = ("tipo", "publicado", "automatico")
    search_fields = ("empresa__razon_social", "nombre_archivo")
    readonly_fields = ("empresa", "tipo", "periodo", "archivo", "nombre_archivo", "generado_por", "automatico",
                       "publicado", "publicado_el", "notificados", "creado")

from django.contrib import admin
from simple_history.admin import SimpleHistoryAdmin

from .models import Actividad, AvancePublicado, PlantillaActividad, PlantillaProyecto, Proyecto


class PlantillaActividadInline(admin.TabularInline):
    model = PlantillaActividad
    extra = 1
    fields = ("orden", "fase", "nombre", "dia_inicio", "duracion_dias", "responsable", "requisito")
    autocomplete_fields = ("requisito",)


@admin.register(PlantillaProyecto)
class PlantillaProyectoAdmin(SimpleHistoryAdmin):
    list_display = ("nombre", "plan", "categoria", "num_actividades", "duracion", "activa")
    list_filter = ("plan", "categoria", "activa")
    inlines = [PlantillaActividadInline]

    @admin.display(description="actividades")
    def num_actividades(self, obj):
        return obj.actividades.count()

    @admin.display(description="duración (días)")
    def duracion(self, obj):
        return obj.duracion_dias


class ActividadInline(admin.TabularInline):
    model = Actividad
    extra = 0
    fields = ("fase", "nombre", "fecha_inicio", "fecha_fin", "responsable", "avance")


@admin.register(Proyecto)
class ProyectoAdmin(SimpleHistoryAdmin):
    list_display = ("nombre", "empresa", "fecha_inicio", "estado")
    list_filter = ("estado",)
    search_fields = ("nombre", "empresa__razon_social")
    raw_id_fields = ("empresa",)
    inlines = [ActividadInline]


@admin.register(AvancePublicado)
class AvancePublicadoAdmin(admin.ModelAdmin):
    list_display = ("proyecto", "creado", "avance_real", "avance_planificado", "notificados", "publicado_por")
    readonly_fields = ("proyecto", "resumen", "avance_real", "avance_planificado", "publicado_por", "notificados", "creado")

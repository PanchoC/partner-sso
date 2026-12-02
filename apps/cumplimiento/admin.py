from django.contrib import admin
from simple_history.admin import SimpleHistoryAdmin

from .models import Cumplimiento, Evaluacion, Evidencia, NivelCalificacion, PlanAccion, RangoSemaforo


@admin.register(NivelCalificacion)
class NivelCalificacionAdmin(admin.ModelAdmin):
    list_display = ("nombre", "valor", "cuenta_en_calculo", "requiere_justificacion", "inicia_vigencia", "color", "orden")
    list_editable = ("valor", "color", "orden")


@admin.register(RangoSemaforo)
class RangoSemaforoAdmin(admin.ModelAdmin):
    list_display = ("nombre", "desde", "color")
    list_editable = ("desde", "color")


class EvaluacionInline(admin.TabularInline):
    model = Evaluacion
    extra = 0
    can_delete = False
    readonly_fields = ("calificacion", "fecha", "observaciones", "justificacion", "usuario", "registrado")


class EvidenciaInline(admin.TabularInline):
    model = Evidencia
    extra = 0
    readonly_fields = ("nombre_original", "cargado_por", "creado")
    fields = ("nombre_original", "descripcion", "cargado_por", "creado")


@admin.register(Cumplimiento)
class CumplimientoAdmin(SimpleHistoryAdmin):
    list_display = ("requisito", "empresa", "sede", "calificacion", "fecha_evaluacion", "vence_el", "aplica")
    list_filter = ("aplica", "calificacion", "requisito__grupo", "empresa")
    search_fields = ("empresa__razon_social", "requisito__codigo", "requisito__descripcion")
    raw_id_fields = ("empresa", "sede", "requisito", "evaluado_por")
    readonly_fields = ("creado", "actualizado")
    inlines = [EvaluacionInline, EvidenciaInline]


@admin.register(PlanAccion)
class PlanAccionAdmin(SimpleHistoryAdmin):
    list_display = ("accion", "cumplimiento", "responsable", "fecha_compromiso", "estado")
    list_filter = ("estado",)
    raw_id_fields = ("cumplimiento",)

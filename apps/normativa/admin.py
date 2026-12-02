from django.contrib import admin
from simple_history.admin import SimpleHistoryAdmin

from .models import GrupoRequisito, Norma, ReglaOrganismoParitario, Requisito


class RequisitoInline(admin.TabularInline):
    model = Requisito
    extra = 0
    fields = ("codigo", "descripcion", "grupo", "aplica_a", "ambito", "peso", "validado", "activo")
    show_change_link = True


@admin.register(Norma)
class NormaAdmin(SimpleHistoryAdmin):
    list_display = ("__str__", "nombre", "pais", "fecha_expedicion", "vigente")
    list_filter = ("pais", "tipo", "vigente")
    search_fields = ("numero", "nombre")
    inlines = [RequisitoInline]


@admin.register(GrupoRequisito)
class GrupoRequisitoAdmin(admin.ModelAdmin):
    list_display = ("nombre", "orden")
    list_editable = ("orden",)
    search_fields = ("nombre",)


@admin.register(Requisito)
class RequisitoAdmin(SimpleHistoryAdmin):
    list_display = (
        "codigo", "descripcion_corta", "norma", "grupo", "aplica_a", "ambito", "organismo_paritario",
        "vigencia_meses", "peso", "validado", "activo",
    )
    list_filter = ("norma__pais", "norma", "grupo", "aplica_a", "ambito", "validado", "activo")
    list_editable = ("peso", "validado", "activo")
    search_fields = ("codigo", "descripcion", "articulo")
    autocomplete_fields = ("norma", "grupo", "sector")
    actions = ["marcar_validados"]
    fieldsets = (
        (None, {"fields": ("norma", "grupo", "codigo", "descripcion", "articulo", "evidencia_esperada")}),
        ("A quién aplica", {"fields": ("aplica_a", "nivel_riesgo", "sector", "ambito", "organismo_paritario")}),
        ("Cálculo y vigencia", {"fields": ("peso", "vigencia_meses", "orden")}),
        ("Estado", {"fields": ("validado", "activo")}),
    )

    @admin.display(description="requisito")
    def descripcion_corta(self, obj):
        return obj.descripcion[:90]

    @admin.action(description="Marcar como validados técnicamente")
    def marcar_validados(self, request, queryset):
        actualizados = queryset.update(validado=True)
        self.message_user(request, f"{actualizados} requisito(s) marcados como validados.")


@admin.register(ReglaOrganismoParitario)
class ReglaOrganismoParitarioAdmin(admin.ModelAdmin):
    list_display = ("pais", "organismo", "minimo_trabajadores", "referencia")
    list_filter = ("pais",)

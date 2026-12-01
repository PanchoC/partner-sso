from django.contrib import admin
from simple_history.admin import SimpleHistoryAdmin

from apps.cuentas.models import AccesoEmpresa

from .models import CentroTrabajo, Contacto, Empresa


class CentroTrabajoInline(admin.TabularInline):
    model = CentroTrabajo
    extra = 0


class ContactoInline(admin.TabularInline):
    model = Contacto
    extra = 0


class AccesoInline(admin.TabularInline):
    model = AccesoEmpresa
    fk_name = "empresa"
    extra = 0
    autocomplete_fields = ("usuario",)
    readonly_fields = ("invitado_por", "creado")


@admin.register(Empresa)
class EmpresaAdmin(SimpleHistoryAdmin):
    list_display = (
        "razon_social", "identificacion_fiscal", "pais", "categoria", "numero_trabajadores",
        "plan", "estado", "tecnico_asignado",
    )
    list_filter = ("pais", "categoria", "plan", "estado", "origen", "nivel_riesgo")
    search_fields = ("razon_social", "nombre_comercial", "identificacion_fiscal")
    readonly_fields = ("categoria", "creado", "actualizado")
    autocomplete_fields = ("tecnico_asignado",)
    inlines = [CentroTrabajoInline, ContactoInline, AccesoInline]


@admin.register(CentroTrabajo)
class CentroTrabajoAdmin(SimpleHistoryAdmin):
    list_display = ("nombre", "empresa", "ciudad", "numero_trabajadores", "es_matriz", "activo")
    list_filter = ("activo", "es_matriz")
    search_fields = ("nombre", "empresa__razon_social", "ciudad")


@admin.register(Contacto)
class ContactoAdmin(SimpleHistoryAdmin):
    list_display = ("nombre", "cargo", "empresa", "email", "telefono", "es_principal")
    search_fields = ("nombre", "email", "empresa__razon_social")

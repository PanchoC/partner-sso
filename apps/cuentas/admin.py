from django.contrib import admin
from django.contrib.auth.admin import UserAdmin
from simple_history.admin import SimpleHistoryAdmin

from .formularios import UsuarioCreacionAdminForm, UsuarioEdicionAdminForm
from .models import AccesoEmpresa, Usuario


class AccesoEmpresaInline(admin.TabularInline):
    model = AccesoEmpresa
    fk_name = "usuario"
    extra = 0
    autocomplete_fields = ("empresa",)
    readonly_fields = ("invitado_por", "creado")


@admin.register(Usuario)
class UsuarioAdmin(SimpleHistoryAdmin, UserAdmin):
    form = UsuarioEdicionAdminForm
    add_form = UsuarioCreacionAdminForm
    ordering = ("email",)
    list_display = ("email", "first_name", "last_name", "rol", "is_active", "last_login")
    list_filter = ("rol", "is_active")
    search_fields = ("email", "first_name", "last_name")
    inlines = [AccesoEmpresaInline]
    fieldsets = (
        (None, {"fields": ("email", "password")}),
        ("Datos personales", {"fields": ("first_name", "last_name", "telefono")}),
        ("Rol y permisos", {"fields": ("rol", "is_active", "is_staff", "is_superuser", "groups")}),
        ("Fechas", {"fields": ("last_login", "date_joined")}),
    )
    add_fieldsets = (
        (None, {"classes": ("wide",), "fields": ("email", "rol", "password1", "password2")}),
    )


@admin.register(AccesoEmpresa)
class AccesoEmpresaAdmin(SimpleHistoryAdmin):
    list_display = ("usuario", "empresa", "activo", "invitado_por", "creado")
    list_filter = ("activo",)
    search_fields = ("usuario__email", "empresa__razon_social")
    autocomplete_fields = ("usuario", "empresa")

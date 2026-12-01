from django.contrib import admin

from .models import Pais, Sector


@admin.register(Pais)
class PaisAdmin(admin.ModelAdmin):
    list_display = ("nombre", "codigo", "activo")
    list_editable = ("activo",)
    search_fields = ("nombre", "codigo")


@admin.register(Sector)
class SectorAdmin(admin.ModelAdmin):
    list_display = ("nombre", "activo")
    list_editable = ("activo",)
    search_fields = ("nombre",)

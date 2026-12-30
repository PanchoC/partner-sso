from django.urls import path

from . import views

app_name = "tableros"

urlpatterns = [
    path("tablero/", views.TableroConsultoraView.as_view(), name="consultora"),
    path("empresas/<int:empresa_pk>/tablero/", views.TableroEmpresaView.as_view(), name="empresa"),
]

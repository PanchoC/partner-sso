from django.urls import path

from . import views

app_name = "nucleo"

urlpatterns = [
    path("", views.inicio, name="inicio"),
    path("empresa-activa/", views.seleccionar_empresa, name="seleccionar_empresa"),
    path("salud/", views.salud, name="salud"),
]

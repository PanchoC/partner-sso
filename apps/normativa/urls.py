from django.urls import path

from . import views

app_name = "normativa"

urlpatterns = [
    path("", views.CatalogoView.as_view(), name="catalogo"),
    path("exportar/", views.ExportarView.as_view(), name="exportar"),
    path("importar/", views.ImportarView.as_view(), name="importar"),
]

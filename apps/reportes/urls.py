from django.urls import path

from . import views

app_name = "reportes"

# Todas las rutas cuelgan de /empresas/<empresa_pk>/reportes/
urlpatterns = [
    path("", views.ReportesView.as_view(), name="lista"),
    path("generar/", views.GenerarView.as_view(), name="generar"),
    path("<int:pk>/", views.DescargarView.as_view(), name="descargar"),
    path("<int:pk>/publicar/", views.PublicarView.as_view(), name="publicar"),
    path("<int:pk>/eliminar/", views.EliminarView.as_view(), name="eliminar"),
    path("exportar/<str:tipo>/", views.ExportarActualView.as_view(), name="exportar"),
]

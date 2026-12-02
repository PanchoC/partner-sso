from django.urls import path

from . import views

app_name = "cumplimiento"

# Todas las rutas cuelgan de /empresas/<empresa_pk>/cumplimiento/
urlpatterns = [
    path("", views.MatrizView.as_view(), name="matriz"),
    path("actualizar/", views.ActualizarMatrizView.as_view(), name="actualizar"),
    path("<int:pk>/", views.RequisitoView.as_view(), name="requisito"),
    path("<int:pk>/evaluar/", views.EvaluarView.as_view(), name="evaluar"),
    path("<int:pk>/evidencias/", views.SubirEvidenciaView.as_view(), name="subir_evidencia"),
    path("<int:pk>/planes/", views.CrearPlanView.as_view(), name="crear_plan"),
    path("evidencias/<int:pk>/", views.DescargarEvidenciaView.as_view(), name="descargar_evidencia"),
    path("evidencias/<int:pk>/eliminar/", views.EliminarEvidenciaView.as_view(), name="eliminar_evidencia"),
    path("planes/<int:pk>/estado/", views.EstadoPlanView.as_view(), name="estado_plan"),
]

from django.urls import path

from . import views

app_name = "proyectos"

# Todas las rutas cuelgan de /empresas/<empresa_pk>/proyectos/
urlpatterns = [
    path("", views.ProyectosView.as_view(), name="lista"),
    path("nuevo/", views.NuevoProyectoView.as_view(), name="crear"),
    path("<int:proyecto_pk>/", views.ProyectoView.as_view(), name="detalle"),
    path("<int:proyecto_pk>/editar/", views.EditarProyectoView.as_view(), name="editar"),
    path("<int:proyecto_pk>/publicar/", views.PublicarAvanceView.as_view(), name="publicar"),
    path("<int:proyecto_pk>/actividades/nueva/", views.NuevaActividadView.as_view(), name="actividad_crear"),
    path("<int:proyecto_pk>/actividades/<int:pk>/", views.ActividadView.as_view(), name="actividad"),
    path("<int:proyecto_pk>/actividades/<int:pk>/editar/", views.EditarActividadView.as_view(), name="actividad_editar"),
    path("<int:proyecto_pk>/actividades/<int:pk>/eliminar/", views.EliminarActividadView.as_view(), name="actividad_eliminar"),
    path("<int:proyecto_pk>/actividades/<int:pk>/avance/", views.AvanceRapidoView.as_view(), name="actividad_avance"),
    path("<int:proyecto_pk>/actividades/<int:pk>/comentar/", views.ComentarView.as_view(), name="actividad_comentar"),
    path("<int:proyecto_pk>/actividades/<int:pk>/adjuntar/", views.AdjuntarView.as_view(), name="actividad_adjuntar"),
    path("adjuntos/<int:pk>/", views.DescargarAdjuntoView.as_view(), name="descargar_adjunto"),
]

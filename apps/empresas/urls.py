from django.urls import path

from . import views

app_name = "empresas"

urlpatterns = [
    path("", views.EmpresaListView.as_view(), name="lista"),
    path("nueva/", views.EmpresaCreateView.as_view(), name="crear"),
    path("<int:empresa_pk>/", views.EmpresaDetailView.as_view(), name="detalle"),
    path("<int:empresa_pk>/editar/", views.EmpresaUpdateView.as_view(), name="editar"),
    # Sedes
    path("<int:empresa_pk>/sedes/nueva/", views.SedeCrearView.as_view(), name="sede_crear"),
    path("<int:empresa_pk>/sedes/<int:pk>/editar/", views.SedeEditarView.as_view(), name="sede_editar"),
    path("<int:empresa_pk>/sedes/<int:pk>/eliminar/", views.SedeEliminarView.as_view(), name="sede_eliminar"),
    # Contactos
    path("<int:empresa_pk>/contactos/nuevo/", views.ContactoCrearView.as_view(), name="contacto_crear"),
    path("<int:empresa_pk>/contactos/<int:pk>/editar/", views.ContactoEditarView.as_view(), name="contacto_editar"),
    path(
        "<int:empresa_pk>/contactos/<int:pk>/eliminar/",
        views.ContactoEliminarView.as_view(),
        name="contacto_eliminar",
    ),
    # Accesos de usuarios cliente
    path("<int:empresa_pk>/accesos/invitar/", views.InvitarClienteView.as_view(), name="invitar"),
    path("<int:empresa_pk>/accesos/<int:pk>/revocar/", views.RevocarAccesoView.as_view(), name="acceso_revocar"),
    path(
        "<int:empresa_pk>/accesos/<int:pk>/reenviar/",
        views.ReenviarInvitacionView.as_view(),
        name="acceso_reenviar",
    ),
]

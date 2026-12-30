from django import forms
from django.utils import timezone
from django.views.generic import TemplateView

from apps.cuentas.models import Usuario
from apps.cumplimiento.servicios import tablero as tablero_cumplimiento
from apps.empresas.models import Empresa
from apps.nucleo.formularios import EstiloFormMixin
from apps.nucleo.models import Pais, Sector
from apps.nucleo.permisos import EmpresaVisibleMixin, PersonalConsultoraRequeridoMixin, puede_editar
from apps.proyectos.servicios import calcular_avance

from . import graficos, servicios


class FiltroCarteraForm(EstiloFormMixin, forms.Form):
    ORDENES = [
        ("cumplimiento", "Menor cumplimiento primero"),
        ("-cumplimiento", "Mayor cumplimiento primero"),
        ("atrasos", "Más atrasos primero"),
        ("nombre", "Por nombre"),
    ]
    pais = forms.ModelChoiceField(label="País", queryset=Pais.objects.filter(activo=True), required=False,
                                  empty_label="Todos los países")
    sector = forms.ModelChoiceField(label="Sector", queryset=Sector.objects.filter(activo=True), required=False,
                                    empty_label="Todos los sectores")
    plan = forms.ChoiceField(label="Plan", choices=[("", "Todos los planes"), *Empresa.Plan.choices], required=False)
    categoria = forms.ChoiceField(label="Categoría", choices=[("", "Todas las categorías"), *Empresa.Categoria.choices],
                                  required=False)
    tecnico = forms.ModelChoiceField(label="Técnico", queryset=Usuario.objects.none(), required=False,
                                     empty_label="Todos los técnicos")
    orden = forms.ChoiceField(label="Orden", choices=ORDENES, required=False)

    def __init__(self, *args, usuario, **kwargs):
        super().__init__(*args, **kwargs)
        if usuario.es_superadmin:
            self.fields["tecnico"].queryset = Usuario.objects.filter(rol=Usuario.Rol.TECNICO, is_active=True)
        else:
            del self.fields["tecnico"]


class TableroConsultoraView(PersonalConsultoraRequeridoMixin, TemplateView):
    """Cartera de empresas activas del usuario: superadmin ve todas, el técnico las suyas."""

    template_name = "tableros/consultora.html"

    def get_context_data(self, **kwargs):
        contexto = super().get_context_data(**kwargs)
        usuario = self.request.user
        filtros = FiltroCarteraForm(self.request.GET or None, usuario=usuario)
        empresas = Empresa.objects.visibles_para(usuario).filter(estado=Empresa.Estado.ACTIVO)
        orden = "cumplimiento"
        if filtros.is_valid():
            datos = filtros.cleaned_data
            for campo in ("pais", "sector", "plan", "categoria"):
                if datos.get(campo):
                    empresas = empresas.filter(**{campo: datos[campo]})
            if datos.get("tecnico"):
                empresas = empresas.filter(tecnico_asignado=datos["tecnico"])
            orden = datos.get("orden") or orden
        filas = servicios.cartera(empresas)
        claves = {
            "cumplimiento": lambda f: (f.cumplimiento.porcentaje is None, f.cumplimiento.porcentaje or 0),
            "-cumplimiento": lambda f: (f.cumplimiento.porcentaje is None, -(f.cumplimiento.porcentaje or 0)),
            "atrasos": lambda f: (-(f.atrasadas + f.cumplimiento.vencidos), f.empresa.razon_social),
            "nombre": lambda f: f.empresa.razon_social,
        }
        filas.sort(key=claves[orden])
        contexto.update(
            filtros=filtros,
            filas=filas,
            ind=servicios.indicadores(filas),
            carga=servicios.carga_por_tecnico(filas) if usuario.es_superadmin else None,
            hoy=timezone.localdate(),
        )
        return contexto


class TableroEmpresaView(EmpresaVisibleMixin, TemplateView):
    """Tablero de gerencia de una empresa: lo que ve el cliente al ingresar."""

    template_name = "tableros/empresa.html"

    def get_context_data(self, **kwargs):
        contexto = super().get_context_data(**kwargs)
        empresa = self.empresa
        hoy = timezone.localdate()
        serie = servicios.serie_mensual(empresa, 12, hoy)
        proyectos = [
            (p, calcular_avance(p.actividades.all(), hoy))
            for p in empresa.proyectos.filter(estado__in=servicios.ESTADOS_ACTIVOS)
        ]
        reportes = empresa.reportes.all()
        if not puede_editar(self.request.user, empresa):
            reportes = reportes.filter(publicado=True)
        contexto.update(
            empresa=empresa,
            datos=tablero_cumplimiento(empresa),
            serie=serie,
            variacion=servicios.variacion(serie),
            grafico=graficos.linea_tendencia(serie, umbrales=servicios.umbrales_semaforo(), ancho=980, alto=280),
            vencimientos=servicios.proximos_vencimientos(empresa, 60, hoy),
            proyectos=proyectos,
            reportes=reportes[:5],
            puede_editar=puede_editar(self.request.user, empresa),
            hoy=hoy,
        )
        return contexto

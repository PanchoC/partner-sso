from django import forms

from apps.cuentas.models import Usuario
from apps.nucleo.formularios import EstiloFormMixin
from apps.nucleo.models import Pais, Sector

from .models import CentroTrabajo, Contacto, Empresa


class EmpresaForm(EstiloFormMixin, forms.ModelForm):
    class Meta:
        model = Empresa
        fields = [
            "razon_social", "nombre_comercial", "identificacion_fiscal", "pais", "sector",
            "nivel_riesgo", "numero_trabajadores", "plan", "origen", "estado",
            "tecnico_asignado", "logo", "actividad", "observaciones", "cliente_puede_cargar_evidencias",
        ]
        widgets = {
            "actividad": forms.Textarea(attrs={"rows": 3}),
            "observaciones": forms.Textarea(attrs={"rows": 3}),
        }

    def __init__(self, *args, usuario=None, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["pais"].queryset = Pais.objects.filter(activo=True)
        self.fields["sector"].queryset = Sector.objects.filter(activo=True)
        self.fields["tecnico_asignado"].queryset = Usuario.objects.filter(rol=Usuario.Rol.TECNICO, is_active=True)

        # Solo el superadministrador reasigna técnicos.
        if usuario is None or not usuario.es_superadmin:
            self.fields["tecnico_asignado"].disabled = True
            self.fields["tecnico_asignado"].help_text = "Solo el superadministrador puede reasignar el técnico."

        # Con sedes registradas, el total se calcula automáticamente.
        if self.instance.pk and self.instance.tiene_sedes:
            self.fields["numero_trabajadores"].disabled = True

        # Habilitado en una fase futura.
        self.fields["cliente_puede_cargar_evidencias"].disabled = True


class CentroTrabajoForm(EstiloFormMixin, forms.ModelForm):
    class Meta:
        model = CentroTrabajo
        fields = ["nombre", "ciudad", "direccion", "numero_trabajadores", "es_matriz", "activo"]


class ContactoForm(EstiloFormMixin, forms.ModelForm):
    class Meta:
        model = Contacto
        fields = ["nombre", "cargo", "email", "telefono", "es_principal"]


class FiltroEmpresasForm(EstiloFormMixin, forms.Form):
    q = forms.CharField(label="Buscar", required=False)
    pais = forms.ModelChoiceField(
        label="País", queryset=Pais.objects.filter(activo=True), required=False, empty_label="Todos los países"
    )
    categoria = forms.ChoiceField(
        label="Categoría", choices=[("", "Todas las categorías"), *Empresa.Categoria.choices], required=False
    )
    plan = forms.ChoiceField(label="Plan", choices=[("", "Todos los planes"), *Empresa.Plan.choices], required=False)
    estado = forms.ChoiceField(
        label="Estado", choices=[("", "Todos los estados"), *Empresa.Estado.choices], required=False
    )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["q"].widget.attrs["placeholder"] = "Razón social o identificación fiscal"

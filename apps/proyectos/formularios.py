from django import forms
from django.utils import timezone

from apps.nucleo.formularios import EstiloFormMixin, selector_fecha

from .models import Actividad, AdjuntoActividad, Proyecto
from .servicios import plantillas_para


class NuevoProyectoForm(EstiloFormMixin, forms.Form):
    plantilla = forms.ModelChoiceField(label="Plantilla", queryset=None, empty_label=None)
    nombre = forms.CharField(label="Nombre del proyecto", max_length=200, required=False,
                             help_text="Vacío: se usa el nombre de la plantilla.")
    fecha_inicio = forms.DateField(label="Fecha de inicio", widget=selector_fecha())

    def __init__(self, *args, empresa, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["plantilla"].queryset = plantillas_para(empresa)
        self.fields["fecha_inicio"].initial = timezone.localdate()


class ProyectoForm(EstiloFormMixin, forms.ModelForm):
    class Meta:
        model = Proyecto
        fields = ["nombre", "estado", "descripcion"]
        widgets = {"descripcion": forms.Textarea(attrs={"rows": 3})}


class ActividadForm(EstiloFormMixin, forms.ModelForm):
    class Meta:
        model = Actividad
        fields = ["fase", "nombre", "fecha_inicio", "fecha_fin", "responsable", "responsable_detalle", "avance",
                  "descripcion"]
        widgets = {
            "fecha_inicio": selector_fecha(),
            "fecha_fin": selector_fecha(),
            "avance": forms.NumberInput(attrs={"min": 0, "max": 100, "step": 5}),
            "descripcion": forms.Textarea(attrs={"rows": 3}),
        }

    def clean(self):
        datos = super().clean()
        inicio, fin = datos.get("fecha_inicio"), datos.get("fecha_fin")
        if inicio and fin and fin < inicio:
            self.add_error("fecha_fin", "La fecha de fin no puede ser anterior a la de inicio.")
        return datos


class AvanceRapidoForm(forms.Form):
    avance = forms.IntegerField(min_value=0, max_value=100)


class ComentarioForm(EstiloFormMixin, forms.Form):
    texto = forms.CharField(label="Comentario", widget=forms.Textarea(attrs={"rows": 2}))


class AdjuntoForm(EstiloFormMixin, forms.ModelForm):
    class Meta:
        model = AdjuntoActividad
        fields = ["archivo"]
        widgets = {"archivo": forms.ClearableFileInput(attrs={"accept": ".pdf,.jpg,.jpeg,.png,.webp"})}


class PublicarAvanceForm(EstiloFormMixin, forms.Form):
    resumen = forms.CharField(
        label="Resumen para el cliente",
        widget=forms.Textarea(attrs={"rows": 5}),
        help_text="Qué se hizo, qué sigue y qué necesitamos del cliente. Se envía por correo a sus usuarios.",
    )

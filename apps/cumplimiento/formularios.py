from django import forms
from django.utils import timezone

from apps.nucleo.formularios import EstiloFormMixin

from .models import Evidencia, NivelCalificacion, PlanAccion


def selector_fecha():
    """El <input type="date"> del navegador solo acepta AAAA-MM-DD, sin importar el idioma."""
    return forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d")


class EvaluacionForm(EstiloFormMixin, forms.Form):
    calificacion = forms.ModelChoiceField(
        label="Calificación", queryset=NivelCalificacion.objects.all(), empty_label=None, widget=forms.RadioSelect
    )
    fecha = forms.DateField(label="Fecha de evaluación", widget=selector_fecha())
    observaciones = forms.CharField(label="Observaciones", required=False, widget=forms.Textarea(attrs={"rows": 3}))
    justificacion = forms.CharField(
        label="Justificación (obligatoria para «No aplica»)",
        required=False,
        widget=forms.Textarea(attrs={"rows": 2}),
    )

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["fecha"].initial = timezone.localdate()
        # Los botones de opción llevan su propio estilo en la plantilla.
        self.fields["calificacion"].widget.attrs["class"] = ""

    def clean(self):
        datos = super().clean()
        calificacion = datos.get("calificacion")
        if calificacion and calificacion.requiere_justificacion and not datos.get("justificacion", "").strip():
            self.add_error("justificacion", "Indique por qué el requisito no aplica.")
        fecha = datos.get("fecha")
        if fecha and fecha > timezone.localdate():
            self.add_error("fecha", "La fecha de evaluación no puede ser futura.")
        return datos


class EvidenciaForm(EstiloFormMixin, forms.ModelForm):
    class Meta:
        model = Evidencia
        fields = ["archivo", "descripcion"]
        widgets = {"archivo": forms.ClearableFileInput(attrs={"accept": ".pdf,.jpg,.jpeg,.png,.webp"})}


class PlanAccionForm(EstiloFormMixin, forms.ModelForm):
    class Meta:
        model = PlanAccion
        fields = ["accion", "responsable", "fecha_compromiso"]
        widgets = {
            "accion": forms.Textarea(attrs={"rows": 2}),
            "fecha_compromiso": selector_fecha(),
        }


class FiltroMatrizForm(EstiloFormMixin, forms.Form):
    ESTADOS = [
        ("", "Todos los estados"),
        ("sin-evaluar", "Sin evaluar"),
        ("vencido", "Vencidos"),
        ("por-vencer", "Por vencer"),
    ]

    q = forms.CharField(label="Buscar", required=False)
    sede = forms.ChoiceField(label="Sede", required=False)
    grupo = forms.ChoiceField(label="Grupo", required=False)
    estado = forms.ChoiceField(label="Estado", required=False)

    def __init__(self, *args, empresa, grupos, **kwargs):
        super().__init__(*args, **kwargs)
        self.fields["q"].widget.attrs["placeholder"] = "Código o texto del requisito"
        self.fields["sede"].choices = [("", "Empresa y todas las sedes"), ("empresa", "Solo requisitos de empresa")] + [
            (str(s.pk), s.nombre) for s in empresa.sedes.filter(activo=True)
        ]
        self.fields["grupo"].choices = [("", "Todos los grupos")] + [(str(g.pk), g.nombre) for g in grupos]
        self.fields["estado"].choices = self.ESTADOS + [
            (n.codigo, n.nombre) for n in NivelCalificacion.objects.all()
        ]

from django import forms

CLASE_CAMPO = (
    "w-full rounded-lg border border-slate-300 bg-slate-50 px-3 py-2 text-sm text-slate-800 "
    "focus:border-azul focus:bg-white focus:outline-none focus:ring-2 focus:ring-azul/20"
)
CLASE_CASILLA = "h-4 w-4 rounded border-slate-300 text-azul focus:ring-azul"


class EstiloFormMixin:
    """Aplica la línea gráfica a todos los campos de un formulario."""

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        for campo in self.fields.values():
            widget = campo.widget
            if isinstance(widget, forms.CheckboxInput):
                widget.attrs.setdefault("class", CLASE_CASILLA)
            else:
                widget.attrs["class"] = f"{widget.attrs.get('class', '')} {CLASE_CAMPO}".strip()


def selector_fecha():
    """El <input type="date"> del navegador solo acepta AAAA-MM-DD, sin importar el idioma."""
    return forms.DateInput(attrs={"type": "date"}, format="%Y-%m-%d")

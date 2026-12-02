"""Catálogo normativo parametrizable.

Ningún requisito legal está escrito en el código: normas, grupos, requisitos y umbrales se
cargan como datos y se editan desde el administrador o mediante importación Excel. Para
agregar otro país basta con cargar sus normas: no hay que programar nada.
"""
from django.core.validators import MinValueValidator
from django.db import models
from django.db.models import Q
from simple_history.models import HistoricalRecords

from apps.nucleo.models import ModeloBase, Pais, Sector


class OrganismoParitario(models.TextChoices):
    """Forma de participación de los trabajadores en cada centro de trabajo."""

    PARTICIPACION_DIRECTA = "participacion", "Participación directa de los trabajadores"
    DELEGADO = "delegado", "Delegado de SST y suplente"
    COMITE = "comite", "Comité paritario de SST"


class Norma(ModeloBase):
    class Tipo(models.TextChoices):
        CODIGO = "codigo", "Código"
        LEY = "ley", "Ley"
        DECRETO = "decreto", "Decreto ejecutivo"
        ACUERDO = "acuerdo", "Acuerdo ministerial"
        RESOLUCION = "resolucion", "Resolución"
        REGLAMENTO = "reglamento", "Reglamento"
        NORMA_TECNICA = "norma_tecnica", "Norma técnica"
        OTRO = "otro", "Otro"

    pais = models.ForeignKey(Pais, on_delete=models.PROTECT, related_name="normas", verbose_name="país")
    tipo = models.CharField("tipo", max_length=20, choices=Tipo.choices)
    numero = models.CharField("número", max_length=60)
    nombre = models.CharField("nombre", max_length=250)
    fecha_expedicion = models.DateField("fecha de expedición", null=True, blank=True)
    version = models.CharField("versión", max_length=30, blank=True)
    vigente = models.BooleanField("vigente", default=True)
    url_fuente = models.URLField("fuente oficial", blank=True)
    notas = models.TextField("notas", blank=True)

    history = HistoricalRecords()

    class Meta:
        verbose_name = "norma"
        verbose_name_plural = "normas"
        ordering = ["pais__nombre", "tipo", "numero"]
        constraints = [models.UniqueConstraint(fields=["pais", "tipo", "numero"], name="norma_unica_por_pais")]

    def __str__(self):
        if self.tipo == self.Tipo.CODIGO:
            return self.nombre  # «Código del Trabajo» y no «Código CT»
        if self.tipo == self.Tipo.OTRO:
            return self.numero  # «Decisión 584»
        return f"{self.get_tipo_display()} {self.numero}"


class GrupoRequisito(ModeloBase):
    """Agrupa requisitos para presentarlos y medirlos juntos (p. ej. "Organismos paritarios")."""

    nombre = models.CharField("nombre", max_length=150, unique=True)
    descripcion = models.TextField("descripción", blank=True)
    orden = models.PositiveSmallIntegerField("orden", default=0)

    class Meta:
        verbose_name = "grupo de requisitos"
        verbose_name_plural = "grupos de requisitos"
        ordering = ["orden", "nombre"]

    def __str__(self):
        return self.nombre


class RequisitoQuerySet(models.QuerySet):
    def aplicables_a(self, empresa):
        """Requisitos activos de normas vigentes del país que aplican a la empresa.

        El filtro por organismo paritario se resuelve por sede al generar la matriz.
        """
        return self.filter(
            activo=True,
            norma__vigente=True,
            norma__pais_id=empresa.pais_id,
            aplica_a__in=[self.model.AplicaA.AMBAS, empresa.categoria],
            nivel_riesgo__in=[self.model.NivelRiesgo.TODOS, empresa.nivel_riesgo],
        ).filter(Q(sector__isnull=True) | Q(sector_id=empresa.sector_id))


class Requisito(ModeloBase):
    class AplicaA(models.TextChoices):
        HASTA_10 = "1-10", "Empresas de 1 a 10 trabajadores"
        MAS_DE_10 = "mas-10", "Empresas de más de 10 trabajadores"
        AMBAS = "ambas", "Todas las empresas"

    class NivelRiesgo(models.TextChoices):
        TODOS = "todos", "Todos los niveles"
        BAJO = "bajo", "Solo riesgo bajo"
        MEDIO = "medio", "Solo riesgo medio"
        ALTO = "alto", "Solo riesgo alto"

    class Ambito(models.TextChoices):
        EMPRESA = "empresa", "Por empresa (una evaluación)"
        SEDE = "sede", "Por sede (una evaluación en cada centro de trabajo)"

    norma = models.ForeignKey(Norma, on_delete=models.PROTECT, related_name="requisitos", verbose_name="norma")
    grupo = models.ForeignKey(
        GrupoRequisito, on_delete=models.PROTECT, related_name="requisitos", verbose_name="grupo"
    )
    codigo = models.CharField("código", max_length=30)
    descripcion = models.TextField("requisito")
    articulo = models.CharField("artículo de referencia", max_length=150, blank=True)
    aplica_a = models.CharField("aplica a", max_length=10, choices=AplicaA.choices, default=AplicaA.AMBAS)
    nivel_riesgo = models.CharField(
        "nivel de riesgo", max_length=10, choices=NivelRiesgo.choices, default=NivelRiesgo.TODOS
    )
    sector = models.ForeignKey(
        Sector,
        on_delete=models.PROTECT,
        null=True,
        blank=True,
        verbose_name="solo para el sector",
        help_text="Vacío: aplica a todos los sectores.",
    )
    ambito = models.CharField("se evalúa", max_length=10, choices=Ambito.choices, default=Ambito.EMPRESA)
    organismo_paritario = models.CharField(
        "solo sedes con",
        max_length=20,
        choices=OrganismoParitario.choices,
        blank=True,
        help_text="Solo para requisitos por sede. Vacío: aplica a todas las sedes.",
    )
    vigencia_meses = models.PositiveSmallIntegerField(
        "vigencia (meses)",
        null=True,
        blank=True,
        help_text="Tras evaluarse como «Cumple», vence a los N meses. Vacío: no vence.",
    )
    evidencia_esperada = models.TextField("evidencia esperada", blank=True)
    peso = models.PositiveSmallIntegerField(
        "peso", default=1, validators=[MinValueValidator(1)], help_text="Importancia relativa en el cálculo."
    )
    validado = models.BooleanField(
        "validado técnicamente",
        default=False,
        help_text="Los requisitos de la carga inicial quedan PENDIENTES DE VALIDACIÓN TÉCNICA.",
    )
    activo = models.BooleanField("activo", default=True)
    orden = models.PositiveSmallIntegerField("orden", default=0)

    objects = RequisitoQuerySet.as_manager()
    history = HistoricalRecords()

    class Meta:
        verbose_name = "requisito"
        verbose_name_plural = "requisitos"
        ordering = ["grupo__orden", "orden", "codigo"]
        constraints = [models.UniqueConstraint(fields=["norma", "codigo"], name="requisito_unico_por_norma")]

    def __str__(self):
        return f"{self.codigo} · {self.descripcion[:80]}"

    def aplica_a_sede(self, sede):
        if self.ambito != self.Ambito.SEDE or not sede.activo:
            return False
        return not self.organismo_paritario or self.organismo_paritario == sede.organismo_paritario


class ReglaOrganismoParitario(models.Model):
    """Umbral de trabajadores por centro de trabajo a partir del cual corresponde cada organismo."""

    pais = models.ForeignKey(Pais, on_delete=models.CASCADE, related_name="reglas_paritarias", verbose_name="país")
    organismo = models.CharField("organismo", max_length=20, choices=OrganismoParitario.choices)
    minimo_trabajadores = models.PositiveIntegerField("desde (trabajadores por sede)")
    referencia = models.CharField("referencia normativa", max_length=150, blank=True)

    class Meta:
        verbose_name = "regla de organismo paritario"
        verbose_name_plural = "reglas de organismo paritario"
        ordering = ["pais__nombre", "minimo_trabajadores"]
        constraints = [models.UniqueConstraint(fields=["pais", "organismo"], name="regla_paritaria_unica")]

    def __str__(self):
        return f"{self.pais}: {self.get_organismo_display()} desde {self.minimo_trabajadores}"

    @classmethod
    def organismo_para(cls, pais_id, trabajadores):
        """Organismo según las reglas del país, o None si el país no tiene reglas cargadas."""
        reglas = list(cls.objects.filter(pais_id=pais_id).order_by("-minimo_trabajadores"))
        if not reglas:
            return None
        for regla in reglas:
            if trabajadores >= regla.minimo_trabajadores:
                return OrganismoParitario(regla.organismo)
        return None

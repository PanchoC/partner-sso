"""Empresas cliente, sus sedes (centros de trabajo) y contactos."""
from django.conf import settings
from django.db import models
from django.db.models import Q, Sum
from simple_history.models import HistoricalRecords

from apps.normativa.models import OrganismoParitario
from apps.nucleo.models import ModeloBase, Pais, Sector


class EmpresaQuerySet(models.QuerySet):
    def visibles_para(self, usuario):
        """Empresas que el usuario puede ver. Es la ÚNICA puerta de entrada a los datos.

        - Superadministrador: todas.
        - Técnico: las que tiene asignadas o a las que se le dio acceso.
        - Cliente: solo aquellas con un acceso activo.
        """
        if usuario is None or not usuario.is_authenticated:
            return self.none()
        if usuario.es_superadmin:
            return self.all()
        if usuario.es_tecnico:
            return self.filter(
                Q(tecnico_asignado=usuario) | Q(accesos__usuario=usuario, accesos__activo=True)
            ).distinct()
        return self.filter(accesos__usuario=usuario, accesos__activo=True).distinct()


class Empresa(ModeloBase):
    class Categoria(models.TextChoices):
        HASTA_10 = "1-10", "De 1 a 10 trabajadores"
        MAS_DE_10 = "mas-10", "Más de 10 trabajadores"

    class Plan(models.TextChoices):
        PLAN_INTEGRAL = "plan_integral", "Plan Integral"
        OUTSOURCING = "outsourcing", "Outsourcing mensual"
        DOCUMENTACION = "documentacion", "Documentación estándar"

    class Origen(models.TextChoices):
        VENTA_EN_LINEA = "venta_en_linea", "Venta en línea"
        COMERCIAL = "comercial", "Gestión comercial"

    class Estado(models.TextChoices):
        PROSPECTO = "prospecto", "Prospecto"
        ACTIVO = "activo", "Activo"
        SUSPENDIDO = "suspendido", "Suspendido"
        FINALIZADO = "finalizado", "Finalizado"

    class NivelRiesgo(models.TextChoices):
        BAJO = "bajo", "Bajo"
        MEDIO = "medio", "Medio"
        ALTO = "alto", "Alto"

    LIMITE_MICROEMPRESA = 10

    razon_social = models.CharField("razón social", max_length=200)
    nombre_comercial = models.CharField("nombre comercial", max_length=200, blank=True)
    identificacion_fiscal = models.CharField(
        "identificación fiscal", max_length=30, help_text="RUC en Ecuador; NIT, RUT, RFC, etc. en otros países."
    )
    pais = models.ForeignKey(Pais, on_delete=models.PROTECT, verbose_name="país")
    sector = models.ForeignKey(Sector, on_delete=models.SET_NULL, null=True, blank=True, verbose_name="sector")
    actividad = models.TextField("actividad económica", blank=True)
    nivel_riesgo = models.CharField(
        "nivel de riesgo", max_length=10, choices=NivelRiesgo.choices, default=NivelRiesgo.MEDIO
    )
    numero_trabajadores = models.PositiveIntegerField(
        "número de trabajadores",
        default=1,
        help_text="Si la empresa tiene sedes registradas, se calcula automáticamente como la suma de las sedes.",
    )
    categoria = models.CharField("categoría", max_length=10, choices=Categoria.choices, editable=False)
    plan = models.CharField("plan contratado", max_length=20, choices=Plan.choices, default=Plan.OUTSOURCING)
    origen = models.CharField("origen", max_length=20, choices=Origen.choices, default=Origen.COMERCIAL)
    estado = models.CharField("estado", max_length=20, choices=Estado.choices, default=Estado.ACTIVO)
    tecnico_asignado = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="empresas_asignadas",
        limit_choices_to={"rol": "tecnico", "is_active": True},
        verbose_name="técnico asignado",
    )
    cliente_puede_cargar_evidencias = models.BooleanField(
        "el cliente puede cargar evidencias",
        default=False,
        help_text="Desactivado en esta etapa: los clientes solo consultan.",
    )
    logo = models.ImageField("logo", upload_to="logos/", blank=True)
    observaciones = models.TextField("observaciones", blank=True)

    objects = EmpresaQuerySet.as_manager()
    history = HistoricalRecords()

    class Meta:
        verbose_name = "empresa cliente"
        verbose_name_plural = "empresas cliente"
        ordering = ["razon_social"]
        constraints = [
            models.UniqueConstraint(fields=["pais", "identificacion_fiscal"], name="empresa_unica_por_pais"),
        ]

    def __str__(self):
        return self.razon_social

    @classmethod
    def categoria_para(cls, trabajadores):
        """Categoría legal según el total de trabajadores (1 a 10 / más de 10)."""
        return cls.Categoria.HASTA_10 if trabajadores <= cls.LIMITE_MICROEMPRESA else cls.Categoria.MAS_DE_10

    @property
    def tiene_sedes(self):
        return self.sedes.filter(activo=True).exists()

    def save(self, *args, **kwargs):
        self.categoria = self.categoria_para(self.numero_trabajadores)
        update_fields = kwargs.get("update_fields")
        if update_fields is not None and "numero_trabajadores" in update_fields:
            kwargs["update_fields"] = set(update_fields) | {"categoria"}
        super().save(*args, **kwargs)

    def recalcular_trabajadores(self):
        """Actualiza el total de trabajadores con la suma de las sedes activas."""
        total = self.sedes.filter(activo=True).aggregate(total=Sum("numero_trabajadores"))["total"]
        if total and total != self.numero_trabajadores:
            self.numero_trabajadores = total
            self.save(update_fields=["numero_trabajadores", "actualizado"])


class CentroTrabajo(ModeloBase):
    """Sede o centro de trabajo. El cumplimiento se evalúa por sede y se consolida por empresa."""

    OrganismoParitario = OrganismoParitario

    empresa = models.ForeignKey(Empresa, on_delete=models.CASCADE, related_name="sedes", verbose_name="empresa")
    nombre = models.CharField("nombre de la sede", max_length=150)
    ciudad = models.CharField("ciudad", max_length=100, blank=True)
    direccion = models.CharField("dirección", max_length=250, blank=True)
    numero_trabajadores = models.PositiveIntegerField("número de trabajadores", default=1)
    es_matriz = models.BooleanField("es la matriz", default=False)
    activo = models.BooleanField("activa", default=True)

    history = HistoricalRecords()

    class Meta:
        verbose_name = "sede"
        verbose_name_plural = "sedes"
        ordering = ["-es_matriz", "nombre"]

    def __str__(self):
        return f"{self.nombre} ({self.empresa})"

    @classmethod
    def organismo_para(cls, trabajadores, pais_id=None):
        """Organismo paritario que corresponde a un centro de trabajo.

        Usa las reglas del catálogo normativo del país (editables en el administrador). Si el
        país no tiene reglas cargadas, aplica los umbrales del Decreto Ejecutivo 255 de Ecuador:
        participación directa de 1 a 9, delegado de 10 a 49 y comité desde 50.
        """
        if trabajadores < 1:
            return None
        if pais_id is not None:
            from apps.normativa.models import ReglaOrganismoParitario

            if ReglaOrganismoParitario.objects.filter(pais_id=pais_id).exists():
                return ReglaOrganismoParitario.organismo_para(pais_id, trabajadores)
        if trabajadores < 10:
            return cls.OrganismoParitario.PARTICIPACION_DIRECTA
        if trabajadores < 50:
            return cls.OrganismoParitario.DELEGADO
        return cls.OrganismoParitario.COMITE

    @property
    def organismo_paritario(self):
        return self.organismo_para(self.numero_trabajadores, self.empresa.pais_id)

    @property
    def organismo_paritario_texto(self):
        organismo = self.organismo_paritario
        return organismo.label if organismo else "Sin trabajadores registrados"

    def save(self, *args, **kwargs):
        super().save(*args, **kwargs)
        self.empresa.recalcular_trabajadores()

    def delete(self, *args, **kwargs):
        empresa = self.empresa
        resultado = super().delete(*args, **kwargs)
        empresa.recalcular_trabajadores()
        return resultado


class Contacto(ModeloBase):
    empresa = models.ForeignKey(Empresa, on_delete=models.CASCADE, related_name="contactos", verbose_name="empresa")
    nombre = models.CharField("nombre", max_length=150)
    cargo = models.CharField("cargo", max_length=100, blank=True)
    email = models.EmailField("correo electrónico", blank=True)
    telefono = models.CharField("teléfono", max_length=30, blank=True)
    es_principal = models.BooleanField("contacto principal", default=False)

    history = HistoricalRecords()

    class Meta:
        verbose_name = "contacto"
        verbose_name_plural = "contactos"
        ordering = ["-es_principal", "nombre"]

    def __str__(self):
        return f"{self.nombre} ({self.empresa})"

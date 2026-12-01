"""Usuarios de la plataforma y sus accesos a empresas cliente."""
from django.contrib.auth.models import AbstractUser, BaseUserManager
from django.db import models
from simple_history.models import HistoricalRecords

from apps.nucleo.models import ModeloBase


class ManagerUsuario(BaseUserManager):
    """Manager para usuarios que ingresan con correo electrónico en lugar de nombre de usuario."""

    use_in_migrations = True

    def _crear(self, email, password, **campos):
        if not email:
            raise ValueError("El correo electrónico es obligatorio.")
        usuario = self.model(email=self.normalize_email(email).lower(), **campos)
        if password:
            usuario.set_password(password)
        else:
            usuario.set_unusable_password()
        usuario.save(using=self._db)
        return usuario

    def create_user(self, email, password=None, **campos):
        campos.setdefault("is_staff", False)
        campos.setdefault("is_superuser", False)
        return self._crear(email, password, **campos)

    def create_superuser(self, email, password=None, **campos):
        campos.setdefault("is_staff", True)
        campos.setdefault("is_superuser", True)
        campos.setdefault("rol", Usuario.Rol.SUPERADMIN)
        return self._crear(email, password, **campos)


class Usuario(AbstractUser):
    """Usuario de la plataforma. Ingresa con su correo electrónico."""

    class Rol(models.TextChoices):
        SUPERADMIN = "superadmin", "Superadministrador"
        TECNICO = "tecnico", "Técnico SSO"
        CLIENTE = "cliente", "Usuario cliente"

    username = None
    email = models.EmailField("correo electrónico", unique=True)
    rol = models.CharField("rol", max_length=20, choices=Rol.choices, default=Rol.CLIENTE)
    telefono = models.CharField("teléfono", max_length=30, blank=True)

    history = HistoricalRecords()

    USERNAME_FIELD = "email"
    REQUIRED_FIELDS = []

    objects = ManagerUsuario()

    class Meta:
        verbose_name = "usuario"
        verbose_name_plural = "usuarios"
        ordering = ["email"]

    def __str__(self):
        return self.nombre_completo or self.email

    @property
    def nombre_completo(self):
        return f"{self.first_name} {self.last_name}".strip()

    @property
    def es_superadmin(self):
        return self.is_superuser or self.rol == self.Rol.SUPERADMIN

    @property
    def es_tecnico(self):
        return self.rol == self.Rol.TECNICO and not self.is_superuser

    @property
    def es_cliente(self):
        return self.rol == self.Rol.CLIENTE and not self.is_superuser

    @property
    def es_personal_consultora(self):
        return self.es_superadmin or self.es_tecnico


class AccesoEmpresa(ModeloBase):
    """Relaciona un usuario con una empresa cliente.

    Un usuario cliente puede tener acceso a varias empresas (grupos empresariales) y
    elige entre ellas con el selector de empresa. Al revocar un acceso se desactiva el
    registro en lugar de borrarlo, para conservar el historial.
    """

    usuario = models.ForeignKey(Usuario, on_delete=models.CASCADE, related_name="accesos", verbose_name="usuario")
    empresa = models.ForeignKey(
        "empresas.Empresa", on_delete=models.CASCADE, related_name="accesos", verbose_name="empresa"
    )
    activo = models.BooleanField("activo", default=True)
    invitado_por = models.ForeignKey(
        Usuario,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="invitaciones_enviadas",
        verbose_name="invitado por",
    )

    history = HistoricalRecords()

    class Meta:
        verbose_name = "acceso a empresa"
        verbose_name_plural = "accesos a empresas"
        constraints = [models.UniqueConstraint(fields=["usuario", "empresa"], name="acceso_unico_usuario_empresa")]

    def __str__(self):
        return f"{self.usuario} → {self.empresa}"

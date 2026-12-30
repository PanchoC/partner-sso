"""Configuración común a todos los entornos.

Todos los valores sensibles se leen de variables de entorno (archivo .env).
"""
from pathlib import Path

import environ
from celery.schedules import crontab
from django.contrib.messages import constants as mensajes

BASE_DIR = Path(__file__).resolve().parent.parent.parent

env = environ.Env(DEBUG=(bool, False))
if (BASE_DIR / ".env").exists():
    environ.Env.read_env(BASE_DIR / ".env")

SECRET_KEY = env("SECRET_KEY", default="inseguro-solo-para-desarrollo")
DEBUG = env("DEBUG")
ALLOWED_HOSTS = env.list("ALLOWED_HOSTS", default=["localhost", "127.0.0.1"])
CSRF_TRUSTED_ORIGINS = env.list("CSRF_TRUSTED_ORIGINS", default=[])

# URL pública de la plataforma: se usa en los enlaces de los correos.
SITIO_URL = env("SITIO_URL", default="http://localhost:8000")
PLATAFORMA_NOMBRE = env("PLATAFORMA_NOMBRE", default="Partner SSO")

INSTALLED_APPS = [
    "django.contrib.admin",
    "django.contrib.auth",
    "django.contrib.contenttypes",
    "django.contrib.sessions",
    "django.contrib.messages",
    "django.contrib.staticfiles",
    "django.contrib.humanize",
    # Terceros
    "axes",
    "simple_history",
    # Propias
    "apps.nucleo",
    "apps.cuentas",
    "apps.empresas",
    "apps.normativa",
    "apps.cumplimiento",
    "apps.proyectos",
    "apps.tableros",
    "apps.reportes",
]

MIDDLEWARE = [
    "django.middleware.security.SecurityMiddleware",
    "whitenoise.middleware.WhiteNoiseMiddleware",
    "django.contrib.sessions.middleware.SessionMiddleware",
    "django.middleware.common.CommonMiddleware",
    "django.middleware.csrf.CsrfViewMiddleware",
    "django.contrib.auth.middleware.AuthenticationMiddleware",
    "django.contrib.messages.middleware.MessageMiddleware",
    "django.middleware.clickjacking.XFrameOptionsMiddleware",
    # Bitácora de auditoría: registra qué usuario hizo cada cambio.
    "simple_history.middleware.HistoryRequestMiddleware",
    # Empresa activa del usuario (selector para grupos empresariales).
    "apps.nucleo.middleware.EmpresaActivaMiddleware",
    # Bloqueo por intentos fallidos: debe ir al final.
    "axes.middleware.AxesMiddleware",
]

ROOT_URLCONF = "config.urls"

TEMPLATES = [
    {
        "BACKEND": "django.template.backends.django.DjangoTemplates",
        "DIRS": [BASE_DIR / "templates"],
        "APP_DIRS": True,
        "OPTIONS": {
            "context_processors": [
                "django.template.context_processors.request",
                "django.contrib.auth.context_processors.auth",
                "django.contrib.messages.context_processors.messages",
                "apps.nucleo.context_processors.plataforma",
            ],
        },
    },
]

WSGI_APPLICATION = "config.wsgi.application"

DATABASES = {
    "default": env.db("DATABASE_URL", default=f"sqlite:///{BASE_DIR / 'db.sqlite3'}"),
}

AUTH_USER_MODEL = "cuentas.Usuario"
AUTHENTICATION_BACKENDS = [
    "axes.backends.AxesStandaloneBackend",
    "django.contrib.auth.backends.ModelBackend",
]
AUTH_PASSWORD_VALIDATORS = [
    {"NAME": "django.contrib.auth.password_validation.UserAttributeSimilarityValidator"},
    {"NAME": "django.contrib.auth.password_validation.MinimumLengthValidator", "OPTIONS": {"min_length": 10}},
    {"NAME": "django.contrib.auth.password_validation.CommonPasswordValidator"},
    {"NAME": "django.contrib.auth.password_validation.NumericPasswordValidator"},
]
# Vigencia del enlace para crear o recuperar la contraseña (72 horas).
PASSWORD_RESET_TIMEOUT = 60 * 60 * 72

LOGIN_URL = "cuentas:login"
LOGIN_REDIRECT_URL = "nucleo:inicio"
LOGOUT_REDIRECT_URL = "cuentas:login"

# Bloqueo tras intentos fallidos de ingreso
AXES_FAILURE_LIMIT = env.int("AXES_FAILURE_LIMIT", default=5)
AXES_COOLOFF_TIME = 1  # horas
AXES_LOCKOUT_PARAMETERS = [["username", "ip_address"]]
# El formulario de ingreso envía el correo en el campo "username". Sin esta línea django-axes
# lo busca en "email" (el USERNAME_FIELD del modelo), registra los fallos sin usuario y el
# bloqueo nunca coincide con el siguiente intento: con la clave correcta se podía entrar.
AXES_USERNAME_FORM_FIELD = "username"
AXES_RESET_ON_SUCCESS = True
AXES_LOCKOUT_TEMPLATE = "cuentas/bloqueado.html"

LANGUAGE_CODE = "es"
TIME_ZONE = "America/Guayaquil"
USE_I18N = True
USE_TZ = True

STATIC_URL = "/static/"
STATIC_ROOT = BASE_DIR / "staticfiles"
STATICFILES_DIRS = [BASE_DIR / "static"]
MEDIA_URL = "/media/"
MEDIA_ROOT = BASE_DIR / "media"
# Las evidencias NUNCA se sirven como archivos públicos: se descargan a través de una vista
# que verifica que el usuario pueda ver la empresa (ver apps/cumplimiento/views.py).
EVIDENCIA_TAMANO_MAXIMO_MB = env.int("EVIDENCIA_TAMANO_MAXIMO_MB", default=10)
# Días de anticipación para marcar un requisito "por vencer".
DIAS_ALERTA_VENCIMIENTO = env.int("DIAS_ALERTA_VENCIMIENTO", default=30)
# Días de anticipación para avisar al técnico de una actividad del cronograma por vencer.
DIAS_ALERTA_ACTIVIDADES = env.int("DIAS_ALERTA_ACTIVIDADES", default=3)

DEFAULT_AUTO_FIELD = "django.db.models.BigAutoField"

# Correo: "consolemail://" imprime los correos en consola; en Docker se usa Mailpit.
vars().update(env.email_url("EMAIL_URL", default="consolemail://"))
DEFAULT_FROM_EMAIL = env("DEFAULT_FROM_EMAIL", default="Grupo Partner Latam <no-responder@grupopartnerlatam.com>")

CELERY_BROKER_URL = env("REDIS_URL", default="redis://localhost:6379/0")
CELERY_TIMEZONE = TIME_ZONE
# Resumen diario de alertas a cada técnico (lunes a viernes, hora de Ecuador).
CELERY_BEAT_SCHEDULE = {
    "alertas-diarias": {
        "task": "proyectos.enviar_alertas_diarias",
        "schedule": crontab(
            hour=env.int("ALERTAS_HORA", default=7), minute=env.int("ALERTAS_MINUTO", default=15), day_of_week="1-5"
        ),
    },
}
CELERY_BEAT_SCHEDULE["informes-mensuales"] = {
    # Día 1 de cada mes: informe ejecutivo del mes anterior para cada empresa activa.
    "task": "reportes.generar_informes_mensuales",
    "schedule": crontab(day_of_month=1, hour=env.int("INFORMES_HORA", default=6), minute=40),
}
# False: los informes automáticos quedan como borrador y el técnico los revisa y publica.
# True: se publican y se envían al cliente sin revisión.
REPORTES_PUBLICAR_AUTOMATICO = env.bool("REPORTES_PUBLICAR_AUTOMATICO", default=False)
CELERY_BEAT_SCHEDULE_FILENAME = str(BASE_DIR / ".celerybeat" / "programacion")

MESSAGE_TAGS = {
    mensajes.DEBUG: "info",
    mensajes.INFO: "info",
    mensajes.SUCCESS: "exito",
    mensajes.WARNING: "aviso",
    mensajes.ERROR: "error",
}

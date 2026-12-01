"""Entorno de pruebas automatizadas (pytest)."""
from .base import *  # noqa: F401,F403

DEBUG = False
SECRET_KEY = "clave-solo-para-pruebas"
SITIO_URL = "http://testserver"
ALLOWED_HOSTS = ["testserver", "localhost"]

# Por defecto las pruebas usan SQLite en memoria; defina TEST_DATABASE_URL para usar PostgreSQL.
DATABASES = {"default": env.db("TEST_DATABASE_URL", default="sqlite://:memory:")}  # noqa: F405

PASSWORD_HASHERS = ["django.contrib.auth.hashers.MD5PasswordHasher"]
EMAIL_BACKEND = "django.core.mail.backends.locmem.EmailBackend"
AXES_ENABLED = False
CELERY_TASK_ALWAYS_EAGER = True
STORAGES = {
    "default": {"BACKEND": "django.core.files.storage.InMemoryStorage"},
    "staticfiles": {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"},
}

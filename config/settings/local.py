"""Entorno de desarrollo local (Docker o máquina del desarrollador)."""
from .base import *  # noqa: F401,F403

DEBUG = env.bool("DEBUG", default=True)  # noqa: F405

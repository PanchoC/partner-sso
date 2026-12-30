#!/bin/sh
# Prepara la base de datos antes de iniciar el servicio web.
# Solo el contenedor "web" lo hace (PREPARAR_BD=1) para evitar que dos contenedores
# migren al mismo tiempo.
set -e

if [ "$PREPARAR_BD" = "1" ]; then
  echo ">> Aplicando migraciones..."
  python manage.py migrate --noinput
  echo ">> Cargando catálogos base (países y sectores)..."
  python manage.py cargar_catalogos
  echo ">> Cargando el catálogo normativo de Ecuador (solo agrega lo que falta)..."
  python manage.py cargar_normativa
  echo ">> Cargando las plantillas de proyecto (solo agrega lo que falta)..."
  python manage.py cargar_plantillas
  python manage.py collectstatic --noinput >/dev/null
fi

exec "$@"

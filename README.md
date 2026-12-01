# Partner SSO · Grupo Partner Latam

Plataforma web para gestionar la implementación y el cumplimiento legal de los sistemas de
gestión de Seguridad y Salud en el Trabajo (SST) de las empresas cliente.

**Stack:** Python 3.12 · Django 5.1 · PostgreSQL 16 · HTMX · Tailwind CSS · Celery + Redis · Docker

---

## Estado: Fase 1 (lista para revisión)

| Fase | Contenido | Estado |
|---|---|---|
| 1 | Estructura, Docker, autenticación, roles, aislamiento entre empresas y clientes con sedes | ✅ Esta entrega |
| 2 | Catálogo normativo parametrizable, carga inicial (Decreto 255 / MDT-2024-196) y matriz de cumplimiento | Pendiente |
| 3 | Plantillas, cronograma, Gantt y alertas | Pendiente |
| 4 | Dashboards y reportes PDF/Excel | Pendiente |
| 5 | Integración con la venta en línea del Plan Integral | Pendiente |
| 6 | Campos personalizados, Metabase, despliegue en la nube y seguridad | Pendiente |

### Qué incluye la Fase 1

- **Ingreso con correo y contraseña**, bloqueo durante 1 hora tras 5 intentos fallidos
  y recuperación de contraseña por correo.
- **Invitación de clientes sin enviar contraseñas.** El cliente recibe un enlace firmado,
  válido una sola vez y por 72 horas, para crear su propia contraseña.
- **Tres roles:**
  - Superadministrador: gestiona todo.
  - Técnico SSO: gestiona solo sus empresas.
  - Usuario cliente: solo consulta.
- **Aislamiento multiempresa.** Toda consulta pasa por `Empresa.objects.visibles_para(usuario)`.
  Si alguien intenta abrir una empresa ajena, recibe un error 404, así que ni siquiera se
  revela que esa empresa existe.
- **Grupos empresariales.** Un gerente puede tener acceso a varias empresas y cambia entre
  ellas con un selector.
- **Empresas cliente** con:
  - Sedes y centros de trabajo.
  - Contactos.
  - Plan contratado, origen, estado y técnico asignado.
  - El interruptor "el cliente puede cargar evidencias", desactivado en esta etapa.
- **Cálculos automáticos:**
  - El total de trabajadores es la suma de las sedes activas.
  - La categoría de la empresa (1 a 10 / más de 10) se calcula a partir de ese total.
  - El organismo paritario se calcula **por sede**: participación directa (1 a 9),
    delegado (10 a 49) o comité (50 o más).
- **Bitácora de auditoría.** Queda registrado quién cambió qué y cuándo, y se puede
  consultar en el historial de cada registro dentro del administrador.
- **Panel de administración** para parametrizar países, sectores, usuarios y accesos.
- **Pruebas automatizadas** de aislamiento, solo lectura del cliente, invitaciones y cálculos.

---

## Instalación local

**Requisito:** [Docker Desktop](https://www.docker.com/products/docker-desktop/) instalado y abierto.

```bash
# 1. Configuración
cp .env.example .env          # En Windows: copy .env.example .env

# 2. Levantar la plataforma (la primera vez tarda unos minutos)
docker compose up --build

# 3. En otra terminal: datos de demostración
docker compose exec web python manage.py cargar_demo

# 4. Correr las pruebas automatizadas
docker compose exec web pytest
```

Después de levantar la plataforma, tendrá disponible:

| Dirección | Qué es |
|---|---|
| http://localhost:8000 | La plataforma |
| http://localhost:8000/admin | Configuración (solo superadministrador) |
| http://localhost:8025 | Bandeja de correos de prueba (Mailpit): aquí llegan las invitaciones |

**Usuarios de demostración.** Todos usan la contraseña `Demo-Partner-2026`.

- `admin@demo.local`: superadministrador.
- `tecnico@demo.local`: técnico SSO con 3 empresas.
- `gerente@demo.local`: cliente con acceso a 2 empresas. Úselo para probar el selector y el modo de solo lectura.

Para crear su propio superadministrador:
`docker compose exec web python manage.py createsuperuser`

### Recorrido sugerido para revisar la fase

1. Ingrese como **técnico**. Abra "Constructora Andina":
   - Tiene 2 sedes que suman 102 trabajadores, así que su categoría es "Más de 10".
   - Una de las sedes requiere delegado y la otra, comité.
2. Agregue una sede o cambie el número de trabajadores de una y vea cómo se recalcula todo.
3. En "Usuarios del cliente", **invite** a un correo cualquiera. Abra http://localhost:8025,
   siga el enlace y cree la contraseña.
4. Vuelva a usar el mismo enlace: debe decir que ya no es válido.
5. Ingrese como **gerente**:
   - Solo ve sus 2 empresas, con selector, y sin botones de edición.
   - Si cambia el número de la URL a otra empresa, recibe 404.

### Verificación realizada (30/11/2026)

- **40 pruebas automatizadas** aprobadas con las migraciones reales.
- **Recorrido en navegador** con los tres roles: 24 verificaciones aprobadas.
  - Ingreso y error de contraseña.
  - Filtros del listado.
  - Cálculo de trabajadores, categoría y organismo paritario por sede.
  - Invitación de un cliente.
  - Modo de solo lectura.
  - Selector de empresas.
  - Bloqueo de accesos indebidos (403 y 404).
  - Vista en celular sin desplazamiento horizontal.
- `manage.py check --deploy` sin observaciones de seguridad relevantes.

### Estilos (CSS)

La plataforma no depende de servicios externos para verse ni para funcionar:

- El CSS está compilado en `static/css/app.css`.
- HTMX está incluido en `static/js/htmx.min.js`.

Si cambia clases de Tailwind en las plantillas, recompile el CSS (requiere Node.js):

```bash
cd frontend
npm install
npm run css
```

---

## Estructura

```
config/               Configuración (settings por entorno, URLs, Celery)
apps/nucleo/          Catálogos (países, sectores), permisos, empresa activa, estado del servicio
apps/cuentas/         Usuarios, roles, accesos, invitaciones, ingreso y contraseñas
apps/empresas/        Empresas cliente, sedes y contactos
templates/            Pantallas con la línea gráfica de Grupo Partner Latam
tests/                Pruebas automatizadas (pytest)
```

## Decisiones registradas

- **Escala de calificación del cumplimiento** (se implementa en la Fase 2, con valores editables):
  - Cada requisito se califica con uno de estos estados: Cumple = 100, Cumple parcialmente = 80,
    Por mejorar = 50, No cumple = 0.
  - Los requisitos marcados "No aplica" se excluyen del cálculo.
  - El porcentaje global se presenta con un semáforo de rangos.
- **El cumplimiento se evalúa por sede** y se consolida por empresa.
- **Los umbrales de organismo paritario** (10 y 50 trabajadores) están en el código por ahora.
  En la Fase 2 pasan al catálogo normativo para que puedan editarse sin programar.
- **Autenticación en dos pasos para administradores:** se incorpora en la Fase 6
  (endurecimiento de seguridad).
- **Tailwind compilado y HTMX incluidos** en el proyecto desde la Fase 1. Así la plataforma
  funciona aunque la red del cliente bloquee servicios externos.

# Partner SSO · Grupo Partner Latam

Plataforma web para gestionar la implementación y el cumplimiento legal de los sistemas de
gestión de Seguridad y Salud en el Trabajo (SST) de las empresas cliente.

**Stack:** Python 3.12 · Django 5.1 · PostgreSQL 16 · HTMX · Tailwind CSS · Celery + Redis · Docker

---

## Estado: Fase 4 (lista para revisión)

| Fase | Contenido | Estado |
|---|---|---|
| 1 | Estructura, Docker, autenticación, roles, aislamiento entre empresas y clientes con sedes | ✅ Entregada |
| 2 | Catálogo normativo parametrizable, carga inicial (Decreto 255 / MDT-2024-196) y matriz de cumplimiento | ✅ Entregada |
| 3 | Plantillas, cronograma, Gantt y alertas | ✅ Entregada |
| 4 | Dashboards y reportes PDF/Excel | ✅ Esta entrega |
| 5 | Integración con la venta en línea del Plan Integral | Pendiente |
| 6 | Campos personalizados, Metabase, despliegue en la nube y seguridad | Pendiente |

### Qué incluye la Fase 4

- **Tablero de la consultora** (pantalla de inicio del personal): cumplimiento promedio, requisitos
  vencidos y por vencer, actividades atrasadas, empresas por nivel del semáforo, **ranking de
  cumplimiento** con el avance del cronograma de cada empresa y **carga por técnico** (solo
  superadministrador). Filtros por país, sector, plan, categoría y técnico. El técnico ve solo sus
  empresas. La tarjeta de ventas en línea se activa en la Fase 5.
- **Tablero de gerencia por empresa** (pantalla de inicio del cliente): cumplimiento legal con
  variación frente al mes anterior, avance real vs planificado, vencidos y por vencer, **tendencia de
  12 meses**, cumplimiento por grupo, sede y norma, vencimientos de 60 días, cronograma e informes.
- **Tendencia mensual reconstruida del historial de evaluaciones** (incluye vencimientos y «No aplica»),
  sobre los requisitos que aplican hoy. Antes de la primera evaluación no se muestra dato.
- **Informe ejecutivo mensual en PDF** con el logo de Grupo Partner Latam y el del cliente (si está
  cargado en la empresa): resumen en una frase, indicadores, tendencia, cumplimiento por grupo y sede,
  requisitos que requieren atención con su plan de acción, vencimientos y actividades atrasadas.
- **Excel**: matriz de cumplimiento (resumen + matriz con colores y filtros) y avance del cronograma.
  El cliente puede descargarlos al día; el técnico también los guarda en el historial.
- **Historial de reportes**: se generan como **borrador**, el técnico los revisa y los **publica**; al
  publicar, cada usuario del cliente recibe un correo. Lo publicado no se puede borrar.
- **Generación programada**: el día 1 de cada mes se crea el informe ejecutivo del mes anterior de cada
  empresa activa y cada técnico recibe un correo para revisarlos
  (`REPORTES_PUBLICAR_AUTOMATICO=True` los publica sin revisión). Manual: `python manage.py generar_informes`.
- **Gráficos en SVG generados en el servidor**: el mismo gráfico sirve en pantalla y en el PDF, sin
  librerías de JavaScript ni servicios externos. La tipografía Archivo va incluida en el proyecto.

### Qué incluía la Fase 3

- **Plantillas de proyecto editables** (Configuración → Plantillas de proyecto) por plan y tamaño de
  empresa: fases, actividades, día de inicio, duración, responsable y requisito legal vinculado.
  Carga inicial (`datos/plantillas_proyecto.json`): Plan Integral (13 días), Outsourcing SSO
  (implementación de 90 días) y Documentación estándar (28 días).
- **Proyectos generados desde la plantilla** a partir de una fecha de inicio. Las actividades de
  requisitos que no aplican a la empresa (por ejemplo, el comité paritario si ninguna sede lo
  requiere) no se crean.
- **Cronograma** por fases con estado calculado (pendiente, en curso, atrasada, completada),
  avance por actividad con botones rápidos (50 % / completada), edición de fechas y responsable,
  comentarios y archivos adjuntos con descarga protegida.
- **Avance real vs planificado**, ponderado por la duración de cada actividad, con la diferencia en
  puntos; también por fase.
- **Diagrama de Gantt** con meses, línea de hoy, avance dentro de cada barra y filtros por estado.
  En celular se desplaza dentro de su caja.
- **Publicar avance al cliente**: el técnico escribe un resumen; queda en «Novedades del proyecto» y
  se envía por correo a los usuarios activos del cliente (uno por uno, sin mostrar las demás
  direcciones).
- **Alertas diarias al técnico** (lunes a viernes, 07:15 hora de Ecuador, configurable): un solo
  correo con sus actividades atrasadas, las que vencen en 3 días y los requisitos legales vencidos o
  por vencer. Las programa el nuevo servicio `beat` (Celery Beat); también se pueden enviar a mano
  con `python manage.py enviar_alertas`.
- La ficha de la empresa muestra el cronograma en curso; el cliente lo consulta sin poder modificarlo.

### Qué incluía la Fase 2

- **Catálogo normativo parametrizable**: normas, grupos y requisitos se editan en el administrador
  (Configuración → Catálogo normativo) sin tocar código. Cada requisito define a quién aplica
  (1 a 10 / más de 10 trabajadores, nivel de riesgo, sector), si se evalúa **por empresa o por sede**,
  si es solo para sedes con delegado o comité, su **vigencia en meses**, la evidencia esperada y su **peso**.
- **Carga inicial de Ecuador** (`datos/normativa_ec.json`): 17 requisitos del Decreto Ejecutivo 255,
  el Acuerdo MDT-2024-196, el Código del Trabajo y la Decisión 584, con artículos tomados de la
  Lista de Verificación SST del Ministerio del Trabajo. **Todos quedan «Pendiente de validación técnica»**;
  los artículos no confirmados dicen «por validar».
- **Umbrales de organismos paritarios** por país en el catálogo (Ecuador: participación directa
  desde 1, delegado desde 10, comité desde 50 trabajadores por sede).
- **Importación y exportación Excel** del catálogo, con listas desplegables. La importación es
  «todo o nada» e indica la fila de cada error.
- **Matriz de cumplimiento por sede**: se genera sola al crear o editar una empresa o una sede, y con
  el botón «Actualizar matriz». Si un requisito deja de aplicar no se borra: se desactiva con su historial.
- **Escala editable**: Cumple 100 · Cumple parcialmente 80 · Por mejorar 50 · No cumple 0 · No aplica
  (excluido, exige justificación). **Semáforo editable** con los mismos rangos.
- **Evaluación con historial**, cálculo de **vencimientos** y alertas «por vencer» (30 días, configurable).
- **Evidencias** (PDF o imagen, máx. 10 MB) guardadas con nombre aleatorio y descargables **solo** a
  través de la plataforma, verificando el acceso a la empresa. `/media/` no se publica.
- **Planes de acción** por requisito con responsable, fecha compromiso y estado.
- **Tablero**: cumplimiento global, por sede, por grupo y por norma; filtros por sede, grupo y estado.
- El cliente ve su porcentaje, la matriz y descarga evidencias, **sin poder modificar nada**.

### Cómo se calcula el cumplimiento

- Porcentaje = Σ(valor × peso) ÷ Σ(100 × peso), sobre los requisitos que aplican.
- «No aplica» se excluye del cálculo.
- **Sin evaluar o vencido cuenta como 0 %**: la falta de evidencia vigente no se considera cumplimiento.
- El porcentaje de cada sede incluye sus requisitos propios y los que se evalúan a nivel de empresa.

### Qué incluía la Fase 1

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
| http://localhost:8025 | Bandeja de correos de prueba (Mailpit): invitaciones, avances y alertas |

**Usuarios de demostración.** Todos usan la contraseña `Demo-Partner-2026`.

- `admin@demo.local`: superadministrador.
- `tecnico@demo.local`: técnico SSO con 3 empresas.
- `gerente@demo.local`: cliente con acceso a 2 empresas. Úselo para probar el selector y el modo de solo lectura.

Para crear su propio superadministrador:
`docker compose exec web python manage.py createsuperuser`

### Recorrido sugerido para revisar la fase

**Fase 4**
1. Como **superadministrador**, la pantalla de inicio es el tablero de la consultora: ranking,
   semáforo y carga por técnico. Filtre por país.
2. Abra Constructora Andina: tablero con 40 % y su tendencia de 12 meses.
3. En «Generar reportes», genere el informe ejecutivo, ábralo y publíquelo; el correo llega a Mailpit.
4. Como **gerente**, la pantalla de inicio es el tablero de su empresa; descargue el informe y la matriz en Excel.

**Fase 3**
1. Como **técnico**, abra Constructora Andina → «Cronograma de implementación»: 17 actividades,
   avance real contra planificado y 3 atrasadas. Pase a la vista **Gantt**.
2. Marque una actividad como completada (✓) y vea subir el avance. Abra otra, comente y adjunte un PDF.
3. Publique un avance al cliente y revise el correo en http://localhost:8025.
4. Ejecute `docker compose exec web python manage.py enviar_alertas` y revise el resumen en Mailpit.
5. Como **gerente**, consulte el mismo cronograma y la novedad publicada.

**Fase 2**
1. Como **técnico**, abra «Catálogo normativo»: verá los 17 requisitos pendientes de validación y
   podrá exportarlos a Excel.
2. Abra «Constructora Andina» → «Ver matriz»: 40 % global, por sede, por grupo y por norma.
3. Abra un requisito «Sin evaluar», califíquelo, cargue un PDF y agregue un plan de acción:
   el porcentaje se recalcula.
4. Como **gerente**, revise la misma matriz en modo consulta y descargue la evidencia.

**Fase 1**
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

### Verificación de la Fase 4 (30/12/2026)

- **128 pruebas automatizadas** aprobadas en SQLite y en PostgreSQL 16 (18 nuevas): reconstrucción
  de la tendencia, cartera y carga, gráfico, contenido del PDF, Excel, borradores, publicación,
  permisos, generación mensual sin duplicados.
- **Recorrido en navegador** (28 verificaciones) con superadministrador, técnico y gerente, incluido
  celular y sin cargar recursos externos.

### Verificación de la Fase 3 (29/12/2026)

- **110 pruebas automatizadas** aprobadas en SQLite y en PostgreSQL 16 (24 nuevas): generación desde
  plantilla, estados, avance ponderado, Gantt, alertas por técnico, aislamiento, solo lectura,
  publicación de avances y adjuntos.
- **Recorrido en navegador** (26 verificaciones) con técnico y gerente, incluida la vista en celular.
- La imagen de Docker se construye en GitHub Actions en cada cambio.

### Verificación de la Fase 2 (01/12/2026)

- **86 pruebas automatizadas** aprobadas (40 de la Fase 1 y 46 nuevas, incluido el bloqueo por intentos fallidos): aplicabilidad, generación
  idempotente, cálculo ponderado, vencimientos, justificación de «No aplica», aislamiento de matrices y
  evidencias entre empresas, solo lectura del cliente, tipos y tamaño de archivo, importación Excel.
- **Recorrido en navegador** con técnico y gerente: catálogo, exportación, matriz, filtros, evaluación,
  evidencia, plan de acción, recálculo del porcentaje, solo lectura y vista en celular.

### Verificación de la Fase 1 (30/11/2026)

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
apps/normativa/       Catálogo normativo, reglas paritarias, importación/exportación Excel
apps/cumplimiento/    Escala, semáforo, matriz, evaluaciones, evidencias y planes de acción
apps/proyectos/       Plantillas, cronogramas, Gantt, avances publicados y alertas
apps/tableros/        Tableros de la consultora y de cada empresa, gráficos SVG
apps/reportes/        Informe ejecutivo PDF, Excel, historial, publicación y envío mensual
datos/                Carga inicial del catálogo de Ecuador (JSON editable)
templates/            Pantallas con la línea gráfica de Grupo Partner Latam
tests/                Pruebas automatizadas (pytest)
```

## Decisiones registradas

- **Escala de calificación**: Cumple 100, Cumple parcialmente 80, Por mejorar 50, No cumple 0 y
  No aplica (excluido). Semáforo con los mismos rangos. Ambos editables en el administrador.
- **El cumplimiento se evalúa por sede** y se consolida por empresa.
- **Sin evaluar o vencido cuenta como 0 %** (criterio conservador).
- **Umbrales de organismo paritario** en el catálogo por país; si un país no tiene reglas, se usan
  los del Decreto 255 de Ecuador.
- **Autenticación en dos pasos para administradores:** se incorpora en la Fase 6
  (endurecimiento de seguridad).
- **Tailwind compilado y HTMX incluidos** en el proyecto desde la Fase 1. Así la plataforma
  funciona aunque la red del cliente bloquee servicios externos.

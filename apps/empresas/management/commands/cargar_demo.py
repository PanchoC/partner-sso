"""Crea datos de demostración para revisar la Fase 1. Solo funciona con DEBUG=True."""
from django.conf import settings
from django.core.management import call_command
from django.core.management.base import BaseCommand, CommandError

from datetime import timedelta

from django.utils import timezone

from apps.cuentas.models import AccesoEmpresa, Usuario
from apps.cumplimiento.models import NivelCalificacion
from apps.cumplimiento.servicios import generar_matriz, registrar_evaluacion
from apps.proyectos.models import PlantillaProyecto
from apps.proyectos.servicios import crear_desde_plantilla
from apps.empresas.models import CentroTrabajo, Contacto, Empresa
from apps.nucleo.models import Pais, Sector

CLAVE_DEMO = "Demo-Partner-2026"


class Command(BaseCommand):
    help = "Carga usuarios y empresas de demostración (solo en desarrollo)."

    def handle(self, *args, **options):
        if not settings.DEBUG:
            raise CommandError("Este comando solo puede usarse en desarrollo (DEBUG=True).")
        call_command("cargar_catalogos")
        call_command("cargar_normativa")
        call_command("cargar_plantillas")

        def usuario(email, rol, nombre, apellido, **extra):
            obj, creado = Usuario.objects.get_or_create(
                email=email, defaults={"rol": rol, "first_name": nombre, "last_name": apellido, **extra}
            )
            if creado:
                obj.set_password(CLAVE_DEMO)
                obj.save()
            return obj

        usuario("admin@demo.local", Usuario.Rol.SUPERADMIN, "Admin", "Partner", is_staff=True, is_superuser=True)
        tecnico = usuario("tecnico@demo.local", Usuario.Rol.TECNICO, "Técnico", "Demo")
        gerente = usuario("gerente@demo.local", Usuario.Rol.CLIENTE, "Gerente", "Demo")

        ecuador = Pais.objects.get(codigo="EC")
        peru = Pais.objects.get(codigo="PE")

        def empresa(ruc, razon, pais, sector, trabajadores, plan):
            obj, _ = Empresa.objects.get_or_create(
                pais=pais,
                identificacion_fiscal=ruc,
                defaults={
                    "razon_social": razon,
                    "sector": Sector.objects.filter(nombre=sector).first(),
                    "numero_trabajadores": trabajadores,
                    "plan": plan,
                    "tecnico_asignado": tecnico,
                },
            )
            return obj

        constructora = empresa(
            "1790000000001", "Constructora Andina S.A.", ecuador, "Construcción", 1, Empresa.Plan.OUTSOURCING
        )
        if not constructora.sedes.exists():
            CentroTrabajo.objects.create(
                empresa=constructora, nombre="Matriz Quito", ciudad="Quito", numero_trabajadores=38, es_matriz=True
            )
            CentroTrabajo.objects.create(
                empresa=constructora, nombre="Obra Guayaquil", ciudad="Guayaquil", numero_trabajadores=64
            )
            Contacto.objects.create(
                empresa=constructora, nombre="Gerente Demo", cargo="Gerente General",
                email="gerente@demo.local", es_principal=True,
            )

        panaderia = empresa(
            "1790000000002", "Panadería La Espiga", ecuador, "Comercio", 6, Empresa.Plan.PLAN_INTEGRAL
        )
        if not panaderia.sedes.exists():
            CentroTrabajo.objects.create(
                empresa=panaderia, nombre="Local Centro", ciudad="Quito", numero_trabajadores=6, es_matriz=True
            )
        empresa("20100000001", "Logística del Pacífico S.A.C.", peru, "Logística y transporte", 25,
                Empresa.Plan.DOCUMENTACION)

        # El gerente demo tiene dos empresas: así se prueba el selector de empresa.
        for e in (constructora, panaderia):
            AccesoEmpresa.objects.get_or_create(usuario=gerente, empresa=e)

        # Matriz de cumplimiento con algunas evaluaciones de ejemplo.
        for e in Empresa.objects.all():
            generar_matriz(e)
        niveles = {n.codigo: n for n in NivelCalificacion.objects.all()}
        hoy = timezone.localdate()
        # Historial: evaluaciones anteriores (más antiguas primero) y luego el estado actual.
        # Las del historial no cambian el resultado final, solo dibujan la tendencia mensual.
        ejemplos = [
            ("EC-DOC-02", None, "por-mejorar", 400, "Reglamento en elaboración."),
            ("EC-RES-02", None, "no-cumple", 380, "Sin técnico registrado."),
            ("EC-PAR-02", "Matriz Quito", "cumple", 700, "Delegado elegido y registrado."),
            ("EC-DOC-02", None, "cumple", 300, "Reglamento aprobado por el Ministerio del Trabajo."),
            ("EC-RES-02", None, "cumple", 350, "Técnico registrado en el SUT."),
            ("EC-POL-01", None, "no-cumple", 240, "Sin política firmada."),
            ("EC-RIE-01", "Matriz Quito", "por-mejorar", 200, "Matriz desactualizada."),
            ("EC-PRO-01", None, "no-cumple", 150, "Sin programa."),
            ("EC-RIE-01", "Obra Guayaquil", "no-cumple", 120, "Obra sin matriz de riesgos."),
            ("EC-POL-01", None, "por-mejorar", 90, "Política firmada, sin socializar."),
            ("EC-RIE-01", "Matriz Quito", "cumple", 40, "Matriz actualizada."),
            ("EC-RIE-01", "Obra Guayaquil", "por-mejorar", 40, "Faltan puestos de la obra nueva."),
            ("EC-RES-03", None, "no-aplica", 30, ""),
            ("EC-POL-01", None, "cumple-parcialmente", 20, "Falta socializar en la obra de Guayaquil."),
            ("EC-PRO-01", None, "por-mejorar", 15, "Programa elaborado, sin registro en el SUT."),
            ("EC-PRO-02", None, "no-cumple", 15, ""),
            ("EC-PAR-03", "Obra Guayaquil", "no-cumple", 10, "Comité sin conformar."),
        ]
        if not constructora.cumplimientos.filter(evaluaciones__isnull=False).exists():
            for codigo, sede, nivel, dias, obs in sorted(ejemplos, key=lambda e: -e[3]):
                filtro = {"sede__nombre": sede} if sede else {"sede__isnull": True}
                fila = constructora.cumplimientos.filter(requisito__codigo=codigo, **filtro).first()
                if fila:
                    registrar_evaluacion(
                        fila, calificacion=niveles[nivel], usuario=tecnico, observaciones=obs,
                        justificacion="La empresa tiene menos de 100 trabajadores y no es de riesgo alto."
                        if nivel == "no-aplica" else "",
                        fecha=hoy - timedelta(days=dias),
                    )

        # Cronogramas de ejemplo: uno en curso con atrasos y uno casi terminado.
        if not constructora.proyectos.exists():
            plantilla = PlantillaProyecto.objects.get(plan=Empresa.Plan.OUTSOURCING)
            proyecto, _ = crear_desde_plantilla(empresa=constructora, plantilla=plantilla, fecha_inicio=hoy - timedelta(days=45))
            for actividad in proyecto.actividades.all():
                dias_desde_inicio = (hoy - actividad.fecha_inicio).days
                if actividad.fecha_fin < hoy - timedelta(days=5):
                    actividad.avance = 100 if actividad.pk % 3 else 60  # algunas quedan atrasadas
                elif dias_desde_inicio > 0:
                    actividad.avance = 30
                actividad.save()
        if not panaderia.proyectos.exists():
            plantilla = PlantillaProyecto.objects.get(plan=Empresa.Plan.PLAN_INTEGRAL)
            proyecto, _ = crear_desde_plantilla(empresa=panaderia, plantilla=plantilla, fecha_inicio=hoy - timedelta(days=8))
            for actividad in proyecto.actividades.filter(fecha_fin__lt=hoy):
                actividad.avance = 100
                actividad.save()

        # Un informe ejecutivo publicado del mes anterior, para que el cliente vea uno.
        from apps.reportes.models import Reporte
        from apps.reportes.servicios import generar, mes_anterior, publicar

        if not constructora.reportes.exists():
            publicar(generar(constructora, Reporte.Tipo.EJECUTIVO, mes_anterior(hoy), usuario=tecnico))

        self.stdout.write(self.style.SUCCESS("Datos de demostración listos."))
        self.stdout.write(f"Contraseña de todos los usuarios demo: {CLAVE_DEMO}")
        self.stdout.write("  admin@demo.local   -> superadministrador")
        self.stdout.write("  tecnico@demo.local -> técnico SSO")
        self.stdout.write("  gerente@demo.local -> cliente con 2 empresas (solo lectura)")

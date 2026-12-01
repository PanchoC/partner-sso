"""Crea datos de demostración para revisar la Fase 1. Solo funciona con DEBUG=True."""
from django.conf import settings
from django.core.management import call_command
from django.core.management.base import BaseCommand, CommandError

from apps.cuentas.models import AccesoEmpresa, Usuario
from apps.empresas.models import CentroTrabajo, Contacto, Empresa
from apps.nucleo.models import Pais, Sector

CLAVE_DEMO = "Demo-Partner-2026"


class Command(BaseCommand):
    help = "Carga usuarios y empresas de demostración (solo en desarrollo)."

    def handle(self, *args, **options):
        if not settings.DEBUG:
            raise CommandError("Este comando solo puede usarse en desarrollo (DEBUG=True).")
        call_command("cargar_catalogos")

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
        empresa("20100000001", "Logística del Pacífico S.A.C.", peru, "Logística y transporte", 25,
                Empresa.Plan.DOCUMENTACION)

        # El gerente demo tiene dos empresas: así se prueba el selector de empresa.
        for e in (constructora, panaderia):
            AccesoEmpresa.objects.get_or_create(usuario=gerente, empresa=e)

        self.stdout.write(self.style.SUCCESS("Datos de demostración listos."))
        self.stdout.write(f"Contraseña de todos los usuarios demo: {CLAVE_DEMO}")
        self.stdout.write("  admin@demo.local   -> superadministrador")
        self.stdout.write("  tecnico@demo.local -> técnico SSO")
        self.stdout.write("  gerente@demo.local -> cliente con 2 empresas (solo lectura)")

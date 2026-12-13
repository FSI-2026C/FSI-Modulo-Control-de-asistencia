"""Carga datos de prueba para la demostración del Sprint 1 (idempotente).

Crea en la empresa 1: una sede provisional, dos trabajadores provisionales
(core.Trabajador, mientras Personal no publique la tabla real) y tres
dispositivos (WEB-01, MOV-01, QR-01). Los catálogos ya los carga la
migración 0002. Equivalente en SQL: database/02_datos_prueba.sql.

Uso:  python manage.py cargar_datos_prueba [--empresa 1]
"""

from django.core.management.base import BaseCommand

from asistencia.models import Dispositivo, Estado, TipoDispositivo
from core.models import CentroCosto, Establecimiento, Trabajador
from core.datos_simulados import SEDES, CENTROS_COSTO, TRABAJADORES as TRABAJADORES_SIMULADOS

ACTOR = "datos_prueba"

DISPOSITIVOS = [
    ("WEB-01", TipoDispositivo.WEB, "Portal web de asistencia"),
    ("MOV-01", TipoDispositivo.MOVIL, "Aplicación móvil"),
    ("QR-01", TipoDispositivo.QR, "Lector QR sede principal"),
]


class Command(BaseCommand):
    help = "Carga trabajadores y dispositivos de prueba para la demo del Sprint 1."

    def add_arguments(self, parser):
        parser.add_argument("--empresa", type=int, default=1, help="empresa_id (por defecto 1)")

    def handle(self, *args, **opciones):
        empresa_id = opciones["empresa"]

        sedes = {}
        for datos_sede in SEDES:
            sedes[datos_sede["codigo_anexo"]], _ = Establecimiento.objects.get_or_create(codigo_anexo=datos_sede["codigo_anexo"], defaults={"nombre": datos_sede["nombre"], "direccion": datos_sede["direccion"]})
        sede = next(iter(sedes.values()))
        centros = {}
        for datos_centro in CENTROS_COSTO:
            centros[datos_centro["codigo"]], _ = CentroCosto.objects.get_or_create(codigo=datos_centro["codigo"], defaults={"descripcion": datos_centro["descripcion"]})
        centro = next(iter(centros.values()))

        for datos in TRABAJADORES_SIMULADOS:
            trabajador, creado = Trabajador.objects.get_or_create(
                empresa_id=empresa_id, tipo_documento=datos["tipo_documento"], numero_documento=datos["numero_documento"],
                defaults={"codigo": datos["codigo"], "apellidos_nombres": datos["apellidos_nombres"], "fecha_ingreso": datos["fecha_ingreso"], "establecimiento": sede, "centro_costo": centro, "rol": datos["rol"]},
            )
            if datos["jefe_codigo"]:
                jefe = Trabajador.objects.filter(empresa_id=empresa_id, codigo=datos["jefe_codigo"]).first()
                if jefe and trabajador.jefe_directo_id != jefe.id:
                    trabajador.jefe_directo = jefe; trabajador.save(update_fields=["jefe_directo"])
            self._informar("trabajador", f"{trabajador.pk} · {trabajador.apellidos_nombres}", creado)

        for codigo, tipo, nombre in DISPOSITIVOS:
            dispositivo, creado = Dispositivo.objects.get_or_create(
                empresa_id=empresa_id,
                codigo=codigo,
                defaults={
                    "establecimiento_id": sede.pk,
                    "tipo_dispositivo_id": tipo,
                    "nombre": nombre,
                    "estado": Estado.ACTIVO,
                    "creado_por": ACTOR,
                },
            )
            self._informar("dispositivo", f"{dispositivo.codigo} ({tipo})", creado)

        self.stdout.write(self.style.SUCCESS("Datos de prueba listos."))

    def _informar(self, entidad: str, detalle: str, creado: bool) -> None:
        estado = "creado" if creado else "ya existía"
        self.stdout.write(f"  {entidad}: {detalle} · {estado}")

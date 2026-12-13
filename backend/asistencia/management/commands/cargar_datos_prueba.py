"""Carga datos de prueba para la demostración (idempotente).

Crea en la empresa 1 los datos externos SIMULADOS (sedes, centros de costo,
roles, trabajadores T0001 a T0010 con su jefe directo; ver `core/simulados`)
y tres dispositivos (WEB-01, MOV-01, QR-01). Los catálogos ya los carga la
migración 0002. Equivalente en SQL: database/02_datos_prueba.sql.
Para cargar además un mes de marcaciones: `python manage.py cargar_mes_simulado`.

Uso:  python manage.py cargar_datos_prueba [--empresa 1]
"""
from django.core.management.base import BaseCommand

from asistencia.simulados.carga import asegurar_dispositivos
from core.simulados.cargador import cargar_datos_externos


class Command(BaseCommand):
    help = "Carga sedes, trabajadores y dispositivos de prueba (SIMULADO) para la demo."

    def add_arguments(self, parser):
        parser.add_argument("--empresa", type=int, default=1, help="empresa_id (por defecto 1)")

    def handle(self, *args, **opciones):
        empresa_id = opciones["empresa"]

        resumen = cargar_datos_externos(empresa_id)
        for entidad in sorted(set(resumen.creados) | set(resumen.existentes)):
            self.stdout.write(
                f"  {entidad}: {resumen.creados.get(entidad, 0)} creados · "
                f"{resumen.existentes.get(entidad, 0)} ya existían"
            )

        creados = asegurar_dispositivos(empresa_id)
        self.stdout.write(f"  dispositivo: {creados} creados · {3 - creados} ya existían")
        self.stdout.write(self.style.SUCCESS("Datos de prueba listos."))

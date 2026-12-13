"""Carga los datos externos SIMULADOS: roles, sedes, centros de costo, trabajadores y jefe directo.

Uso:  python manage.py cargar_datos_externos_simulados [--empresa 1]
Equivalente SQL: database/02_datos_prueba.sql. Idempotente.
"""
from django.core.management.base import BaseCommand

from core.simulados.cargador import cargar_datos_externos


class Command(BaseCommand):
    help = "Carga los datos SIMULADOS de trabajadores, sedes, centros de costo, roles y jefe directo."

    def add_arguments(self, parser):
        parser.add_argument("--empresa", type=int, default=1, help="empresa_id (por defecto 1)")

    def handle(self, *args, **opciones):
        resumen = cargar_datos_externos(opciones["empresa"])
        for entidad in sorted(set(resumen.creados) | set(resumen.existentes)):
            self.stdout.write(
                f"  {entidad}: {resumen.creados.get(entidad, 0)} creados · "
                f"{resumen.existentes.get(entidad, 0)} ya existían"
            )
        self.stdout.write(self.style.SUCCESS("Datos externos simulados listos (SIMULADO)."))

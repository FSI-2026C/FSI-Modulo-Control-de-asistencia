"""Carga un mes SIMULADO de marcaciones: puntualidad, tardanzas, faltas, feriados y turnos nocturnos.

Funciona desde una base vacía (solo con `migrate`): crea los datos externos simulados,
los dispositivos, los turnos y las marcaciones. Es idempotente: un mes ya cargado no se
vuelve a cargar (las marcaciones son inmutables y no se pueden borrar).

Uso:  python manage.py cargar_mes_simulado [--mes 2026-10] [--empresa 1] [--semilla 2026]
Todo lo que carga es SIMULADO: no son personas ni marcaciones reales.
"""
from datetime import datetime

from django.core.management.base import BaseCommand, CommandError
from zoneinfo import ZoneInfo

from asistencia.simulados import generador, plan
from asistencia.simulados.carga import cargar_mes, interpretar_mes, resumen_por_trabajador


class Command(BaseCommand):
    help = "Carga un mes SIMULADO de marcaciones (puntualidad, tardanzas, faltas, feriados y turnos nocturnos)."

    def add_arguments(self, parser):
        parser.add_argument("--mes", default=plan.MES_POR_DEFECTO, help="Mes cerrado en formato AAAA-MM (por defecto 2026-10)")
        parser.add_argument("--empresa", type=int, default=1, help="empresa_id (por defecto 1)")
        parser.add_argument("--semilla", type=int, default=plan.SEMILLA_POR_DEFECTO, help="Semilla: la misma semilla da los mismos datos")

    def handle(self, *args, **opciones):
        hoy = datetime.now(ZoneInfo(plan.ZONA_HORARIA)).date()
        try:
            anio, mes = interpretar_mes(opciones["mes"], hoy)
        except ValueError as error:
            raise CommandError(str(error)) from error

        resultado = cargar_mes(opciones["empresa"], anio, mes, opciones["semilla"])
        self.stdout.write(
            f"  dispositivos creados: {resultado.dispositivos_creados} · turnos creados: {resultado.turnos_creados}"
        )
        if resultado.ya_cargado:
            self.stdout.write(self.style.WARNING(
                f"El mes {anio}-{mes:02d} ya estaba cargado: no se agregó nada (las marcaciones son inmutables)."
            ))
            return

        self.stdout.write(f"  Mes {anio}-{mes:02d} · SIMULADO · {resultado.marcaciones_creadas} marcaciones")
        self.stdout.write("  trabajador  puntual  tardanza  falta  feriado  nocturno")
        for codigo, c in sorted(resumen_por_trabajador(resultado.dias).items()):
            self.stdout.write(
                f"  {codigo:<11}{c[generador.PUNTUAL]:>7}{c[generador.TARDANZA]:>10}"
                f"{c[generador.FALTA]:>7}{c[generador.FERIADO]:>9}{c['NOC']:>10}"
            )
        self.stdout.write(self.style.SUCCESS("Mes simulado cargado (SIMULADO)."))

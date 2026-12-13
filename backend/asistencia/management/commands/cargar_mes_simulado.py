"""Carga un mes completo de asistencia SIMULADA e idempotente.
Uso: python manage.py cargar_mes_simulado --empresa 1 --anio 2026 --mes 11
"""
import calendar
from datetime import date, datetime, time, timedelta
from django.core.management import call_command
from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone
from asistencia.models import Marcacion, TipoMarcacion, Dispositivo, Turno, TurnoDia, Estado, SiNo
from core.models import Trabajador, RegistroDiaSimulado

class Command(BaseCommand):
    help = "Carga un mes SIMULADO con puntualidad, tardanzas, faltas, feriados y turnos nocturnos."
    def add_arguments(self, parser):
        parser.add_argument('--empresa', type=int, default=1)
        parser.add_argument('--anio', type=int, default=2026)
        parser.add_argument('--mes', type=int, default=11)
    @transaction.atomic
    def handle(self, *args, **opts):
        empresa, anio, mes = opts['empresa'], opts['anio'], opts['mes']
        if mes < 1 or mes > 12: raise ValueError('El mes debe estar entre 1 y 12.')
        call_command('cargar_datos_prueba', empresa=empresa, verbosity=0)
        trabajadores = list(Trabajador.objects.filter(empresa_id=empresa, activo=True).order_by('id'))
        if not trabajadores: raise ValueError('No hay trabajadores activos para simular.')
        turno_dia, _ = Turno.objects.get_or_create(empresa_id=empresa, nombre="Mañana", defaults={"hora_entrada": time(8,0), "hora_salida": time(17,0), "tolerancia_min": 10, "refrigerio_min": 60, "creado_por": "carga_mes_simulado"})
        turno_noche, _ = Turno.objects.get_or_create(empresa_id=empresa, nombre="Nocturno", defaults={"hora_entrada": time(22,0), "hora_salida": time(6,0), "cruza_medianoche": SiNo.SI, "tolerancia_min": 10, "refrigerio_min": 60, "creado_por": "carga_mes_simulado"})
        for turno in (turno_dia, turno_noche):
            for numero in range(1, 8):
                TurnoDia.objects.get_or_create(turno=turno, dia_semana=numero, defaults={"laborable": SiNo.NO if numero >= 6 else SiNo.SI, "creado_por": "carga_mes_simulado"})
        web = Dispositivo.objects.get(empresa_id=empresa, codigo='WEB-01')
        movil = Dispositivo.objects.get(empresa_id=empresa, codigo='MOV-01')
        tipos = {x.codigo: x for x in TipoMarcacion.objects.all()}
        feriados = {date(anio, 11, 1)} if mes == 11 else set()
        creados = 0
        for trabajador in trabajadores:
            nocturno = trabajador.codigo == 'T0002'
            for dia in range(1, calendar.monthrange(anio, mes)[1] + 1):
                fecha = date(anio, mes, dia); wd = fecha.weekday()
                if fecha in feriados:
                    estado, turno, nota = 'FER', 'Sin turno', 'Feriado simulado'
                elif wd >= 5:
                    estado, turno, nota = 'DES', 'Sin turno', 'Descanso semanal'
                elif (dia + trabajador.id) % 11 == 0:
                    estado, turno, nota = 'FAL', 'Mañana', 'Falta simulada'
                elif (dia + trabajador.id) % 4 == 0:
                    estado, turno, nota = 'TAR', 'Nocturno' if nocturno else 'Mañana', 'Tardanza simulada'
                else:
                    estado, turno, nota = 'PRE', 'Nocturno' if nocturno else 'Mañana', 'Puntualidad simulada'
                RegistroDiaSimulado.objects.update_or_create(trabajador=trabajador, fecha=fecha, defaults={'empresa_id': empresa, 'estado': estado, 'turno_nombre': turno, 'es_feriado': fecha in feriados, 'observacion': nota})
                if estado not in ('FAL', 'FER', 'DES'):
                    entrada = datetime.combine(fecha, time(22, 0) if nocturno else time(8, 10 if estado == 'TAR' else 0), tzinfo=timezone.get_current_timezone())
                    salida = datetime.combine(fecha + (timedelta(days=1) if nocturno else timedelta()), time(6, 0) if nocturno else time(17, 0), tzinfo=timezone.get_current_timezone())
                    dispositivo = movil if nocturno else web
                    for codigo, momento in [('ENT', entrada), ('SAL', salida)]:
                        if not Marcacion.objects.filter(trabajador_id=trabajador.id, fecha_hora=momento, tipo_marcacion=tipos[codigo]).exists():
                            Marcacion.objects.create(empresa_id=empresa, trabajador_id=trabajador.id, fecha_hora=momento, tipo_marcacion=tipos[codigo], dispositivo=dispositivo, creado_por='carga_mes_simulado')
                            creados += 1
        self.stdout.write(self.style.SUCCESS(f'Mes simulado listo: {len(trabajadores)} trabajadores, {calendar.monthrange(anio, mes)[1]} días; {creados} marcaciones nuevas.'))

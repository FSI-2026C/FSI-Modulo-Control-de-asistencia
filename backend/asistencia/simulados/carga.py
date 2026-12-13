"""Carga el mes simulado en la base de datos (idempotente) · issue #50.

Desde una base recién migrada crea todo lo que necesita: datos externos
simulados, dispositivos, turnos y las marcaciones. Las marcaciones son
inmutables, así que repetir la carga de un mes ya cargado no hace nada.
"""
from collections import Counter
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo

from django.conf import settings
from django.db import transaction

from asistencia.models import Dispositivo, Estado, Marcacion, SiNo, Turno
from asistencia.services import personal as servicio_personal
from asistencia.services import turnos as servicio_turnos
from asistencia.simulados import generador, plan
from core.models import Establecimiento, Trabajador
from core.simulados.cargador import cargar_datos_externos


@dataclass
class ResultadoCarga:
    anio: int
    mes: int
    ya_cargado: bool = False
    marcaciones_creadas: int = 0
    turnos_creados: int = 0
    dispositivos_creados: int = 0
    dias: list[generador.DiaSimulado] = field(default_factory=list)

    def conteo(self, estado: str) -> int:
        return sum(1 for d in self.dias if d.estado == estado)

    @property
    def dias_nocturnos(self) -> int:
        return sum(1 for d in self.dias if d.nocturno and d.estado in (generador.PUNTUAL, generador.TARDANZA))


def interpretar_mes(texto: str, hoy: date) -> tuple[int, int]:
    """«AAAA-MM» → (año, mes). Solo meses ya cerrados: no se simulan marcaciones futuras."""
    try:
        anio_txt, mes_txt = texto.strip().split("-")
        anio, mes = int(anio_txt), int(mes_txt)
        date(anio, mes, 1)
    except (ValueError, AttributeError) as exc:
        raise ValueError(f"Mes inválido «{texto}». Use el formato AAAA-MM, por ejemplo 2026-10.") from exc
    if (anio, mes) >= (hoy.year, hoy.month):
        raise ValueError(
            f"El mes {anio}-{mes:02d} no ha terminado: solo se simulan meses cerrados (anteriores a {hoy:%Y-%m})."
        )
    return anio, mes


def asegurar_dispositivos(empresa_id: int) -> int:
    """Crea los dispositivos WEB-01, MOV-01 y QR-01 si no existen. Devuelve cuántos creó."""
    sede = Establecimiento.objects.get(codigo_anexo="0000")
    creados = 0
    for codigo, tipo, nombre in plan.DISPOSITIVOS:
        _, nuevo = Dispositivo.objects.get_or_create(
            empresa_id=empresa_id,
            codigo=codigo,
            defaults={
                "establecimiento_id": sede.pk,
                "tipo_dispositivo_id": tipo,
                "nombre": nombre,
                "estado": Estado.ACTIVO,
                "creado_por": plan.ACTOR,
            },
        )
        creados += int(nuevo)
    return creados


def asegurar_turnos(empresa_id: int) -> int:
    """Crea los turnos simulados (con sus siete días) si no existen. Devuelve cuántos creó."""
    creados = 0
    for turno in plan.TURNOS.values():
        if Turno.objects.filter(empresa_id=empresa_id, nombre=turno.nombre).exists():
            continue
        dias = [
            {"dia_semana": d, "laborable": SiNo.SI if d in turno.dias_laborables else SiNo.NO}
            for d in range(1, 8)
        ]
        servicio_turnos.crear_turno(
            {
                "empresa_id": empresa_id,
                "nombre": turno.nombre,
                "hora_entrada": turno.hora_entrada,
                "hora_salida": turno.hora_salida,
                "tolerancia_min": turno.tolerancia_min,
                "refrigerio_min": turno.refrigerio_min,
                "cruza_medianoche": SiNo.SI if turno.cruza_medianoche else SiNo.NO,
            },
            dias,
            plan.ACTOR,
        )
        creados += 1
    return creados


def _rango_utc(anio: int, mes: int) -> tuple[datetime, datetime]:
    zona = ZoneInfo(settings.TIME_ZONE)
    inicio = datetime(anio, mes, 1, tzinfo=zona)
    siguiente = datetime(anio + (mes == 12), 1 if mes == 12 else mes + 1, 1, tzinfo=zona)
    return inicio.astimezone(timezone.utc), (siguiente + timedelta(days=2)).astimezone(timezone.utc)


@transaction.atomic
def cargar_mes(
    empresa_id: int = 1,
    anio: int = 2026,
    mes: int = 10,
    semilla: int = plan.SEMILLA_POR_DEFECTO,
    ahora: datetime | None = None,
) -> ResultadoCarga:
    ahora = ahora or datetime.now(timezone.utc)
    resultado = ResultadoCarga(anio, mes)

    cargar_datos_externos(empresa_id)
    resultado.dispositivos_creados = asegurar_dispositivos(empresa_id)
    resultado.turnos_creados = asegurar_turnos(empresa_id)

    inicio, fin = _rango_utc(anio, mes)
    if Marcacion.objects.filter(
        empresa_id=empresa_id, creado_por=plan.ACTOR, fecha_hora__gte=inicio, fecha_hora__lt=fin
    ).exists():
        resultado.ya_cargado = True
        return resultado

    trabajadores = [
        generador.TrabajadorSim(t.pk, t.codigo, t.fecha_ingreso, t.fecha_cese)
        for t in Trabajador.objects.filter(empresa_id=empresa_id, activo=True)
    ]
    primero = date(anio, mes, 1)
    ultimo = (primero.replace(day=28) + timedelta(days=4)).replace(day=1) - timedelta(days=1)
    dias, simuladas = generador.generar_mes(
        trabajadores, anio, mes, semilla, servicio_personal.feriados(primero, ultimo), ahora
    )

    dispositivos = {d.codigo: d for d in Dispositivo.objects.filter(empresa_id=empresa_id)}
    antes = Marcacion.objects.count()
    Marcacion.objects.bulk_create(
        [
            Marcacion(
                empresa_id=empresa_id,
                trabajador_id=m.trabajador_id,
                fecha_hora=m.fecha_hora,
                tipo_marcacion_id=m.tipo,
                dispositivo=dispositivos[m.dispositivo],
                es_manual=SiNo.NO,
                latitud=m.latitud,
                longitud=m.longitud,
                ip_origen=m.ip_origen,
                creado_por=plan.ACTOR,
            )
            for m in simuladas
        ],
        batch_size=500,
        ignore_conflicts=True,
    )
    resultado.marcaciones_creadas = Marcacion.objects.count() - antes
    resultado.dias = dias
    return resultado


def resumen_por_trabajador(dias: list[generador.DiaSimulado]) -> dict[str, Counter]:
    """codigo → Counter(PUN, TAR, FAL, FER, NOC)."""
    tabla: dict[str, Counter] = {}
    for d in dias:
        c = tabla.setdefault(d.codigo_trabajador, Counter())
        c[d.estado] += 1
        if d.nocturno and d.estado in (generador.PUNTUAL, generador.TARDANZA):
            c["NOC"] += 1
    return tabla

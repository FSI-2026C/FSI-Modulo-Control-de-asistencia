"""Genera los días y las marcaciones de un mes (función pura, sin base de datos).

Reglas SIMULADAS (la consolidación real la define HU-05):
- Puntual: la entrada llega entre 15 minutos antes y la hora de entrada + tolerancia.
- Tardanza: la entrada llega después de la tolerancia (hasta 45 minutos más).
- Falta: día laborable sin ninguna marcación.
- Feriado: día laborable del turno que cae en feriado; nadie marca.
- Turno nocturno: la entrada es de noche y la salida (y el refrigerio) ocurren
  después de medianoche, ya en el día siguiente.
El resultado es determinista: la misma semilla produce los mismos datos.
"""
import calendar
import random
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal
from zoneinfo import ZoneInfo

from asistencia.simulados import plan

PUNTUAL, TARDANZA, FALTA, FERIADO = "PUN", "TAR", "FAL", "FER"


@dataclass(frozen=True)
class TrabajadorSim:
    id: int
    codigo: str
    fecha_ingreso: date
    fecha_cese: date | None = None


@dataclass(frozen=True)
class DiaSimulado:
    codigo_trabajador: str
    trabajador_id: int
    fecha: date
    estado: str  # PUN, TAR, FAL o FER
    turno: str
    nocturno: bool
    minutos_tardanza: int = 0
    feriado: str | None = None


@dataclass(frozen=True)
class MarcacionSimulada:
    trabajador_id: int
    fecha_hora: datetime  # con zona horaria, en UTC
    tipo: str  # ENT, IRF, FRF, SAL
    dispositivo: str
    latitud: Decimal | None
    longitud: Decimal | None
    ip_origen: str | None


def _local(dia: date, hora, zona: ZoneInfo, desplazamiento: timedelta = timedelta()) -> datetime:
    return datetime.combine(dia, hora, tzinfo=zona) + desplazamiento


def _marcaciones_del_dia(trabajador: TrabajadorSim, turno: plan.TurnoSim, dia: date, entrada_seg: int, rng, zona):
    entrada_prog = _local(dia, turno.hora_entrada, zona)
    salida_prog = _local(dia, turno.hora_salida, zona, timedelta(days=1 if turno.cruza_medianoche else 0))
    duracion = salida_prog - entrada_prog

    entrada = entrada_prog + timedelta(seconds=entrada_seg)
    salida = salida_prog + timedelta(seconds=rng.randint(0, 30 * 60))
    eventos = [("ENT", entrada)]
    if turno.refrigerio_min > 0:
        ini = entrada_prog + duracion * 0.55 + timedelta(seconds=rng.randint(0, 15 * 60))
        fin = ini + timedelta(minutes=turno.refrigerio_min, seconds=rng.randint(0, 5 * 60))
        eventos += [("IRF", ini), ("FRF", fin)]
    eventos.append(("SAL", salida))

    codigo = rng.choices(list(plan.PESOS_METODO), weights=list(plan.PESOS_METODO.values()))[0]
    latitud = longitud = ip = None
    if codigo.startswith("MOV"):
        latitud = Decimal(f"{plan.LATITUD_BASE + rng.uniform(-0.002, 0.002):.6f}")
        longitud = Decimal(f"{plan.LONGITUD_BASE + rng.uniform(-0.002, 0.002):.6f}")
    elif codigo.startswith("WEB"):
        ip = f"192.0.2.{rng.randint(10, 99)}"  # rango reservado para documentación

    return [
        MarcacionSimulada(
            trabajador_id=trabajador.id,
            fecha_hora=momento.astimezone(timezone.utc),
            tipo=tipo,
            dispositivo=codigo,
            latitud=latitud,
            longitud=longitud,
            ip_origen=ip,
        )
        for tipo, momento in eventos
    ]


def generar_mes(
    trabajadores: list[TrabajadorSim],
    anio: int,
    mes: int,
    semilla: int,
    feriados: dict[date, str],
    ahora: datetime,
) -> tuple[list[DiaSimulado], list[MarcacionSimulada]]:
    """Días y marcaciones del mes para cada trabajador que figure en el plan."""
    zona = ZoneInfo(plan.ZONA_HORARIA)
    ultimo = calendar.monthrange(anio, mes)[1]
    dias_mes = [date(anio, mes, d) for d in range(1, ultimo + 1)]

    resumen: list[DiaSimulado] = []
    marcaciones: list[MarcacionSimulada] = []

    for trabajador in sorted(trabajadores, key=lambda t: t.codigo):
        if trabajador.codigo not in plan.PLAN_TRABAJADORES:
            continue
        nombre_turno, n_tardanzas, n_faltas = plan.PLAN_TRABAJADORES[trabajador.codigo]
        turno = plan.TURNOS[nombre_turno]
        rng = random.Random(f"{semilla}|{anio}-{mes:02d}|{trabajador.codigo}")

        laborables = [
            d
            for d in dias_mes
            if d.isoweekday() in turno.dias_laborables
            and d >= trabajador.fecha_ingreso
            and (trabajador.fecha_cese is None or d <= trabajador.fecha_cese)
        ]
        trabajados = [d for d in laborables if d not in feriados]
        elegidos = trabajados[:]
        rng.shuffle(elegidos)
        faltas = set(elegidos[:n_faltas])
        tardanzas = set(elegidos[n_faltas : n_faltas + n_tardanzas])

        for dia in laborables:
            if dia in feriados:
                resumen.append(
                    DiaSimulado(trabajador.codigo, trabajador.id, dia, FERIADO, nombre_turno,
                                turno.es_nocturno, 0, feriados[dia])
                )
                continue
            if dia in faltas:
                resumen.append(
                    DiaSimulado(trabajador.codigo, trabajador.id, dia, FALTA, nombre_turno, turno.es_nocturno)
                )
                continue

            tolerancia_seg = turno.tolerancia_min * 60
            if dia in tardanzas:
                entrada_seg = rng.randint(tolerancia_seg + 60, (turno.tolerancia_min + 45) * 60)
                estado, minutos = TARDANZA, entrada_seg // 60
            else:
                entrada_seg = rng.randint(-15 * 60, tolerancia_seg)
                estado, minutos = PUNTUAL, 0

            del_dia = _marcaciones_del_dia(trabajador, turno, dia, entrada_seg, rng, zona)
            if any(m.fecha_hora > ahora for m in del_dia):
                continue  # un día que aún no terminó no se simula
            marcaciones.extend(del_dia)
            resumen.append(
                DiaSimulado(trabajador.codigo, trabajador.id, dia, estado, nombre_turno,
                            turno.es_nocturno, minutos)
            )

    return resumen, marcaciones
